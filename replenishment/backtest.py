"""Chronological, two-week stock targets from item histories and scaled peer histories."""

import argparse
import csv
import gzip
import io
import json
import math
from bisect import bisect_right
from collections import Counter
from datetime import date, timedelta
from fractions import Fraction
from functools import cache
from itertools import accumulate
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TRAIN = 24
CALIBRATION = 12
HORIZON = 2
TARGETS = (80, 95)
POOL_WEIGHTS = (0, 25, 50, 75, 100)
METHODS = ("zero", "trailing_mean", "item_quantile", "pooled_quantile")
DECISION_FIELDS = ("origin", "sku", "target", "actual", "method", "order_units")


def read_panel(data_dir):
    source = json.loads((data_dir / "source.json").read_text())
    first = date.fromisoformat(source["first_week"])
    last = date.fromisoformat(source["last_week"])
    if first.weekday() != 0 or last.weekday() != 0 or last < first:
        raise ValueError("Week boundaries must be Mondays in increasing order")
    weeks = [first + timedelta(weeks=i) for i in range((last - first).days // 7 + 1)]
    index = {week.isoformat(): i for i, week in enumerate(weeks)}
    panel = {}
    with gzip.open(data_dir / "weekly.csv.gz", "rt", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            sku, week, units = row["sku"], row["week"], int(row["units"])
            if not sku or week not in index or units <= 0:
                raise ValueError(f"Invalid weekly observation for {sku!r} on {week}")
            if sku not in panel:
                panel[sku] = [0] * len(weeks)
            i = index[week]
            if panel[sku][i] != 0:
                raise ValueError(f"Duplicate item/week: {sku} {week}")
            panel[sku][i] = units
    return weeks, panel


def frozen_cohort(panel):
    return sorted(
        sku
        for sku, units in panel.items()
        if 4 <= sum(x > 0 for x in units[:TRAIN]) <= 12
    )


class HistoricalDistribution:
    """Two-week empirical distributions visible at one issue date."""

    def __init__(self, panel, cohort, origin, excluded_weeks=()):
        if len(cohort) < 2:
            raise ValueError("Peer borrowing requires at least two eligible items")
        starts = [
            t
            for t in range(origin - 1)
            if t not in excluded_weeks and t + 1 not in excluded_weeks
        ]
        self.h = len(starts)
        self.peers = len(cohort) - 1
        self.items = {}
        self.scales = {}
        counts = Counter()
        for sku in cohort:
            history = panel[sku][:origin]
            pairs = sorted(history[t] + history[t + 1] for t in starts)
            total = sum(pairs)
            if total <= 0 or len(pairs) != self.h:
                raise ValueError("Incomplete or zero-scale item history")
            self.items[sku] = pairs
            self.scales[sku] = total
            for value, frequency in Counter(pairs).items():
                counts[Fraction(value, total)] += frequency
        self.ratios = sorted(counts)
        self.cumulative = [0, *accumulate(counts[r] for r in self.ratios)]

    def quantiles(self, sku, candidates):
        """Map (target percent, peer weight percent) to the integer demand quantile."""
        values, total = self.items[sku], self.scales[sku]
        h, peers = self.h, self.peers

        # Ratios use sums: every SKU has the same h observations, so the factor
        # of h in each historical two-week mean cancels in the scale transfer.
        @cache
        def masses(capacity):
            own = bisect_right(values, capacity)
            cutoff = Fraction(capacity, total)
            all_items = self.cumulative[bisect_right(self.ratios, cutoff)]
            return own, all_items - own

        out = {}
        upper = math.ceil(self.ratios[-1] * total)
        for target, weight in candidates:
            if weight == 0:
                out[target, weight] = values[(target * h - 1) // 100]
                continue
            low, high = -1, upper
            while high - low > 1:
                mid = (low + high) // 2
                own, other = masses(mid)
                # At integer mid, ceil(peer_value * item_scale / peer_scale)
                # is <= mid exactly when peer_value / peer_scale <= mid / item_scale.
                numerator = (100 - weight) * own * peers + weight * other
                if numerator >= target * h * peers:
                    high = mid
                else:
                    low = mid
            out[target, weight] = high
        return out


def recent_target(units, origin):
    """Two weeks times mean sales in the four most recent weeks, half units rounded up."""
    return (sum(units[origin - 4 : origin]) + 1) // 2


def loss(actual, order, target):
    shortage = max(actual - order, 0)
    excess = max(order - actual, 0)
    return shortage * (target // (100 - target)) + excess


def origins(size):
    first_test = TRAIN + CALIBRATION
    if size < first_test + HORIZON:
        raise ValueError("At least one complete test horizon is required")
    return range(TRAIN, first_test, HORIZON), range(
        first_test, size - HORIZON + 1, HORIZON
    )


def choose_weights(scores):
    # The second sort key favours the item-only baseline whenever it ties.
    return {q: min(POOL_WEIGHTS, key=lambda w: (scores[q, w], w)) for q in TARGETS}


def csv_text(fields, rows):
    text = io.StringIO(newline="")
    writer = csv.writer(text, lineterminator="\n")
    writer.writerow(fields)
    writer.writerows(rows)
    return text.getvalue().encode("utf-8")


def evaluate(weeks, panel, excluded_weeks=()):
    cohort = frozen_cohort(panel)
    warmup, test = origins(len(weeks))
    grid = [(q, w) for q in TARGETS for w in POOL_WEIGHTS]
    scores = Counter()
    for t in warmup:
        historical = HistoricalDistribution(panel, cohort, t, excluded_weeks)
        for sku in cohort:
            actual = sum(panel[sku][t : t + HORIZON])
            for (q, w), order in historical.quantiles(sku, grid).items():
                scores[q, w] += loss(actual, order, q)
    selected = choose_weights(scores)
    calibration = [
        (
            f"{q / 100:.2f}",
            f"{w / 100:.2f}",
            len(warmup),
            len(warmup) * len(cohort),
            scores[q, w],
            selected[q] == w,
        )
        for q, w in grid
    ]
    decisions = []
    totals = {(q, method): Counter() for q in TARGETS for method in METHODS}
    needed = sorted({(q, w) for q in TARGETS for w in (0, selected[q])})
    for t in test:
        historical = HistoricalDistribution(panel, cohort, t, excluded_weeks)
        for sku in cohort:
            units = panel[sku]
            actual = sum(units[t : t + HORIZON])
            trailing = recent_target(units, t)
            quantiles = historical.quantiles(sku, needed)
            for q in TARGETS:
                orders = (0, trailing, quantiles[q, 0], quantiles[q, selected[q]])
                for method, order in zip(METHODS, orders, strict=True):
                    decisions.append(
                        (
                            weeks[t].isoformat(),
                            sku,
                            f"{q / 100:.2f}",
                            actual,
                            method,
                            order,
                        )
                    )
                    row = totals[q, method]
                    row["count"] += 1
                    row["actual"] += actual
                    row["ordered"] += order
                    row["short"] += max(actual - order, 0)
                    row["excess"] += max(order - actual, 0)
                    row["loss"] += loss(actual, order, q)
                    row["covered"] += actual <= order
    summary = []
    for (q, method), a in totals.items():
        count, actual = a["count"], a["actual"]
        fill = f"{1 - a['short'] / actual:.8f}" if actual else ""
        summary.append(
            (
                f"{q / 100:.2f}",
                method,
                len(test),
                count,
                actual,
                a["ordered"],
                a["short"],
                a["excess"],
                a["loss"],
                f"{a['loss'] / count:.8f}",
                f"{a['covered'] / count:.8f}",
                fill,
            )
        )
    return {
        "calibration.csv": csv_text(
            (
                "target",
                "pool_weight",
                "origins",
                "decisions",
                "weighted_loss",
                "selected",
            ),
            calibration,
        ),
        "decisions.csv.gz": csv_text(DECISION_FIELDS, decisions),
        "summary.csv": csv_text(
            (
                "target",
                "method",
                "origins",
                "decisions",
                "actual_units",
                "order_units",
                "short_units",
                "excess_units",
                "weighted_loss",
                "mean_loss",
                "coverage",
                "fill_rate",
            ),
            summary,
        ),
    }


def gap_sensitivity(weeks, panel, primary):
    # The source archive has no invoices at all in this complete calendar week.
    gap = weeks.index(date(2010, 12, 27))
    if any(series[gap] for series in panel.values()):
        raise ValueError("Gap sensitivity expects no observed sales in week 2010-12-27")
    alternative = evaluate(weeks, panel, excluded_weeks={gap})

    def records(results, name):
        return csv.DictReader(io.StringIO(results[name].decode("utf-8")))

    def selected(results):
        return {
            r["target"]: r["pool_weight"]
            for r in records(results, "calibration.csv")
            if r["selected"] == "True"
        }

    primary_weights, alternative_weights = selected(primary), selected(alternative)
    rows = []
    for base, omitted in zip(
        records(primary, "summary.csv"),
        records(alternative, "summary.csv"),
        strict=True,
    ):
        target, method = base["target"], base["method"]
        pooled = method == "pooled_quantile"
        rows.append(
            (
                target,
                method,
                base["decisions"],
                primary_weights[target] if pooled else "",
                alternative_weights[target] if pooled else "",
                base["weighted_loss"],
                omitted["weighted_loss"],
                int(omitted["weighted_loss"]) - int(base["weighted_loss"]),
                omitted["short_units"],
                omitted["excess_units"],
            )
        )
    return csv_text(
        (
            "target",
            "method",
            "decisions",
            "primary_pool_weight",
            "gap_pool_weight",
            "primary_weighted_loss",
            "gap_weighted_loss",
            "loss_change",
            "gap_short_units",
            "gap_excess_units",
        ),
        rows,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=ROOT / "data")
    p.add_argument("--results", type=Path, default=ROOT / "results")
    p.add_argument(
        "--write",
        action="store_true",
        help="replace generated result files (default: verify)",
    )
    args = p.parse_args()
    weeks, panel = read_panel(args.data)
    outputs = evaluate(weeks, panel)
    outputs["gap-sensitivity.csv"] = gap_sensitivity(weeks, panel, outputs)
    if args.write:
        args.results.mkdir(parents=True, exist_ok=True)
    for name, expected in outputs.items():
        path = args.results / name
        if args.write:
            if name.endswith(".gz"):
                with (
                    path.open("wb") as file,
                    gzip.GzipFile(fileobj=file, filename="", mode="wb", mtime=0) as gz,
                ):
                    gz.write(expected)
            else:
                path.write_bytes(expected)
        else:
            current = path.read_bytes()
            if name.endswith(".gz"):
                current = gzip.decompress(current)
            if current != expected:
                raise SystemExit(f"Result mismatch: {name}")
    print(
        f"{len(frozen_cohort(panel))} frozen SKUs; {len(origins(len(weeks))[1])} held-out origins."
    )
    print(outputs["summary.csv"].decode(), end="")


if __name__ == "__main__":
    main()
