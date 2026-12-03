"""Independent integer-arithmetic audit of the published replenishment experiment."""

import argparse
import csv
import gzip
import hashlib
import io
import json
import math
import re
from bisect import bisect_right
from collections import Counter, defaultdict
from datetime import date, timedelta
from fractions import Fraction
from itertools import pairwise
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGETS = {"0.80": 4, "0.95": 19}  # cost of one unit short; one excess unit costs one
METHODS = ("zero", "trailing_mean", "item_quantile", "pooled_quantile")
WEIGHTS = (0, 1, 2, 3, 4)  # numerator in quarters
WEEK = timedelta(days=7)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_panel(data):
    meta = json.loads((data / "source.json").read_text())
    first, last = (date.fromisoformat(meta[key]) for key in ("first_week", "last_week"))
    require(
        first.weekday() == last.weekday() == 0 and first <= last, "invalid week bounds"
    )
    weeks = (last - first).days // 7 + 1
    require(weeks >= 38, "no complete test horizon")
    panel = defaultdict(lambda: [0] * weeks)
    with gzip.open(data / "weekly.csv.gz", "rb") as compressed:
        facts = compressed.read()
    require(
        hashlib.sha256(facts).hexdigest() == meta["csv_sha256"],
        "weekly panel checksum differs",
    )
    n_rows = 0
    observed = set()
    with io.StringIO(facts.decode("utf-8"), newline="") as stream:
        for row in csv.DictReader(stream):
            d = date.fromisoformat(row["week"])
            i = (d - first).days // 7
            sku = row["sku"]
            u = int(row["units"])
            require(first <= d <= last and d.weekday() == 0, "invalid fact week")
            require(re.fullmatch("[0-9]{5}[A-Z]?", sku) and u > 0, "invalid fact")
            require(panel[sku][i] == 0, "duplicate sku-week")
            panel[sku][i] = u
            n_rows += 1
            observed.add(i)
    require(
        n_rows == meta["panel_rows"]
        and sum(map(sum, panel.values())) == meta["panel_units"],
        "weekly panel manifest totals differ",
    )
    require(
        len(panel) == meta["sku_count"] and weeks == meta["complete_weeks"],
        "panel dimensions differ",
    )
    require(
        [(first + i * WEEK).isoformat() for i in range(weeks) if i not in observed]
        == meta["weeks_without_eligible_sales"],
        "missing sales weeks differ",
    )
    cohort = {s: p for s, p in panel.items() if 4 <= sum(x > 0 for x in p[:24]) <= 12}
    require(len(cohort) >= 2, "insufficient training cohort for leave-one-item-out")
    return first, weeks, cohort


def cost(actual, order, short_cost):
    return short_cost * max(actual - order, 0) + max(order - actual, 0)


def brute_item(history, short_cost):
    """A piecewise-linear empirical loss reaches its first minimum at a sample knot or zero."""
    return min(
        sorted({0, *history}),
        key=lambda order: sum(cost(y, order, short_cost) for y in history),
    )


class PeerOracle:
    """Count rational peer observations below each candidate order without forming float-scaled orders."""

    def __init__(self, samples):
        self.samples = samples
        self.totals = {s: sum(values) for s, values in samples.items()}
        # Sorting unique rational values once also handles large tied masses, particularly zero.
        histogram = Counter(
            Fraction(y, self.totals[s]) for s, values in samples.items() for y in values
        )
        self.support = sorted(histogram)
        self.cumulative = [0]
        for x in self.support:
            self.cumulative.append(self.cumulative[-1] + histogram[x])
        self.total_obs = self.cumulative[-1]

    def all_orders(self, sku, short_cost, own_order, quarters):
        own = self.samples[sku]
        h = len(own)
        scale = self.totals[sku]
        n_peers = self.total_obs - h
        high = max(own[-1], math.ceil(self.support[-1] * scale))
        results = {}
        counts = {}
        for w in quarters:
            if w == 0:
                results[w] = own_order
                continue
            lo, hi = -1, high
            while hi - lo > 1:
                x = (hi + lo) // 2
                if x not in counts:
                    item_hits = bisect_right(own, x)
                    all_hits = self.cumulative[
                        bisect_right(self.support, Fraction(x, scale))
                    ]
                    counts[x] = item_hits, all_hits - item_hits
                item_hits, peer_hits = counts[x]
                mass_num = (4 - w) * item_hits * n_peers + w * peer_hits * h
                # q = short_cost / (short_cost + 1). Include equality for smallest minimizer.
                if mass_num * (short_cost + 1) >= short_cost * 4 * h * n_peers:
                    hi = x
                else:
                    lo = x
            results[w] = hi
        return results


def read_csv(path):
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def unique_index(rows, key):
    by = {}
    for row in rows:
        k = key(row)
        require(k not in by, f"duplicate result key {k}")
        by[k] = row
    return by


def learning_samples(panel, end, gaps):
    return sorted(
        a + b
        for j, (a, b) in enumerate(pairwise(panel[:end]))
        if j not in gaps and j + 1 not in gaps
    )


def replay(start, weeks, cohort, records, gaps=()):
    scheduled = list(range(24, weeks - 1, 2))
    calibration = scheduled[:6]
    holdout = scheduled[6:]
    require(
        holdout and all(a + 1 < b for a, b in pairwise(scheduled)),
        "overlapping origins",
    )
    calibration_cost = Counter()
    selected = {}
    totals = defaultdict(Counter)
    period = defaultdict(Counter)
    for t in scheduled:
        if t == holdout[0]:
            for q in TARGETS:
                selected[q] = min(WEIGHTS, key=lambda w: (calibration_cost[q, w], w))
        stamp = (start + t * WEEK).isoformat()
        samples = {s: learning_samples(p, t, gaps) for s, p in cohort.items()}
        oracle = PeerOracle(samples)
        for sku, p in cohort.items():
            actual = p[t] + p[t + 1]
            for q, penalty in TARGETS.items():
                empirical = brute_item(samples[sku], penalty)
                candidates = oracle.all_orders(
                    sku,
                    penalty,
                    empirical,
                    WEIGHTS if t in calibration else [selected[q]],
                )
                if t in calibration:
                    for w, order in candidates.items():
                        calibration_cost[q, w] += cost(actual, order, penalty)
                    continue
                orders = {
                    "zero": 0,
                    "trailing_mean": (sum(p[t - 4 : t]) + 1) // 2,
                    "item_quantile": empirical,
                    "pooled_quantile": candidates[selected[q]],
                }
                for method, order in orders.items():
                    if records is not None:
                        k = (stamp, sku, q, method)
                        require(k in records, f"missing eligible decision {k}")
                        row = records.pop(k)
                        require(
                            (int(row["actual"]), int(row["order_units"]))
                            == (actual, order),
                            f"demand or decision mismatch {k}",
                        )
                    a = totals[q, method]
                    a.update(
                        decisions=1,
                        actual_units=actual,
                        order_units=order,
                        short_units=max(actual - order, 0),
                        excess_units=max(order - actual, 0),
                        weighted_loss=cost(actual, order, penalty),
                        covered=int(actual <= order),
                    )
                    period[q, stamp][method] += cost(actual, order, penalty)
    require(not records, "extra unregistered decisions")
    return totals, period, selected, calibration_cost, len(calibration), len(holdout)


def verify(data, results):
    start, weeks, cohort = read_panel(data)
    with gzip.open(results / "decisions.csv.gz", "rt", newline="") as f:
        records = unique_index(
            csv.DictReader(f),
            lambda r: (r["origin"], r["sku"], r["target"], r["method"]),
        )
    totals, period, selected, calibration_cost, n_cal, n_test = replay(
        start, weeks, cohort, records
    )
    scores = unique_index(
        read_csv(results / "calibration.csv"),
        lambda r: (r["target"], Fraction(r["pool_weight"])),
    )
    for (q, w), loss in calibration_cost.items():
        r = scores.pop((q, Fraction(w, 4)))
        require(
            int(r["origins"]) == n_cal and int(r["decisions"]) == n_cal * len(cohort),
            "calibration denominator differs",
        )
        require(
            int(r["weighted_loss"]) == loss and r["selected"] == str(w == selected[q]),
            f"calibration differs {(q, w)}",
        )
    require(not scores, "unknown calibration setting")
    summary = unique_index(
        read_csv(results / "summary.csv"), lambda r: (r["target"], r["method"])
    )
    for key, a in totals.items():
        row = summary.pop(key)
        for field in (
            "decisions",
            "actual_units",
            "order_units",
            "short_units",
            "excess_units",
            "weighted_loss",
        ):
            require(int(row[field]) == a[field], f"summary differs for {key} {field}")
        require(int(row["origins"]) == n_test, "holdout denominator differs")
        averages = {
            "mean_loss": a["weighted_loss"] / a["decisions"],
            "coverage": a["covered"] / a["decisions"],
        }
        if a["actual_units"]:
            averages["fill_rate"] = 1 - a["short_units"] / a["actual_units"]
        else:
            require(row["fill_rate"] == "", "fill rate must be empty for zero demand")
        for field, expected in averages.items():
            require(
                math.isclose(float(row[field]), expected, rel_tol=0, abs_tol=5.1e-9),
                f"summary differs for {key} {field}",
            )
    require(not summary, "unknown summary rows")
    meta = json.loads((data / "source.json").read_text())
    gaps = {
        (date.fromisoformat(day) - start).days // 7
        for day in meta["weeks_without_any_source_rows"]
    }
    gap_totals, _, gap_weights, _, _, _ = replay(start, weeks, cohort, None, gaps)
    gap_rows = unique_index(
        read_csv(results / "gap-sensitivity.csv"), lambda r: (r["target"], r["method"])
    )
    for (q, method), a in gap_totals.items():
        row = gap_rows.pop((q, method))
        primary = totals[q, method]["weighted_loss"]
        comparisons = {
            "decisions": a["decisions"],
            "primary_weighted_loss": primary,
            "gap_weighted_loss": a["weighted_loss"],
            "loss_change": a["weighted_loss"] - primary,
            "gap_short_units": a["short_units"],
            "gap_excess_units": a["excess_units"],
        }
        for field, expected in comparisons.items():
            require(
                int(row[field]) == expected,
                f"gap sensitivity differs for {q} {method} {field}",
            )
        for field, weights in (
            ("primary_pool_weight", selected),
            ("gap_pool_weight", gap_weights),
        ):
            expected = f"{weights[q] / 4:.2f}" if method == "pooled_quantile" else ""
            require(
                row[field] == expected,
                f"gap sensitivity weight differs for {q} {method} {field}",
            )
    require(not gap_rows, "unknown gap sensitivity rows")
    return period, len(cohort), n_test


def paired_csv(period, n_sku, n_origins):
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(
        (
            "target",
            "held_out_origin",
            "sku_decisions",
            "item_loss",
            "pooled_loss",
            "pooled_minus_item",
            "other_origins",
            "other_decisions",
            "other_mean_pooled_minus_item",
        )
    )
    for q in TARGETS:
        rows = sorted(
            (stamp, v) for (target, stamp), v in period.items() if target == q
        )
        net = sum(v["pooled_quantile"] - v["item_quantile"] for _, v in rows)
        for stamp, v in rows:
            item, pooled = v["item_quantile"], v["pooled_quantile"]
            other_decisions = (n_origins - 1) * n_sku
            other_mean = (
                f"{(net - (pooled - item)) / other_decisions:.6f}"
                if other_decisions
                else ""
            )
            writer.writerow(
                (
                    q,
                    stamp,
                    n_sku,
                    item,
                    pooled,
                    pooled - item,
                    n_origins - 1,
                    other_decisions,
                    other_mean,
                )
            )
    return buffer.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "data")
    parser.add_argument("--results", type=Path, default=ROOT / "results")
    parser.add_argument(
        "--write-paired",
        action="store_true",
        help="write the paired period sensitivity table after verifying every decision",
    )
    args = parser.parse_args()
    period, n_sku, n_origins = verify(args.data, args.results)
    text = paired_csv(period, n_sku, n_origins)
    dest = args.results / "paired-origins.csv"
    if args.write_paired:
        dest.write_text(text)
    else:
        require(dest.read_text() == text, "paired-origin report differs")
    print(
        f"Verified {n_sku:,} cohort SKUs and {n_origins} holdout periods across {len(METHODS) * len(TARGETS) * n_sku * n_origins:,} decisions."
    )


if __name__ == "__main__":
    main()
