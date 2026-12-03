"""Replay stock carryover and a common per-period unit purchasing cap."""

import argparse
import csv
import gzip
import heapq
import io
from bisect import bisect_right
from pathlib import Path

from .backtest import (
    ROOT,
    TARGETS,
    TRAIN,
    frozen_cohort,
    origins,
    read_panel,
    recent_target,
)


def proportional(needs, cap):
    budget = min(cap, sum(needs.values()))
    total = sum(needs.values())
    if budget == total:
        return dict(needs)
    orders = {s: n * budget // total for s, n in needs.items()}
    rank = sorted(needs, key=lambda s: (-(needs[s] * budget % total), s))
    for sku in rank[: budget - sum(orders.values())]:
        orders[sku] += 1
    return orders


def marginal_orders(samples, opening, needs, cap):
    """Buy highest marginal-value units first. All SKU histories have equal length."""
    orders = dict.fromkeys(needs, 0)
    queue = [(bisect_right(samples[s], opening[s]), s) for s in needs if needs[s]]
    heapq.heapify(queue)
    remaining = min(cap, sum(needs.values()))
    while remaining:
        count, sku = heapq.heappop(queue)
        stock = opening[sku] + orders[sku]
        # Benefit stays constant up to the next demand breakpoint.
        batch = min(samples[sku][count] - stock, needs[sku] - orders[sku], remaining)
        orders[sku] += batch
        remaining -= batch
        if orders[sku] < needs[sku]:
            heapq.heappush(queue, (bisect_right(samples[sku], stock + batch), sku))
    return orders


def certify(samples, opening, needs, orders, cap):
    """Check feasibility and the best single-unit exchange after allocation."""
    if sum(orders.values()) != min(cap, sum(needs.values())):
        raise ValueError("Unspent or exceeded feasible purchase allowance")
    taken, available = [], []
    for sku, n in orders.items():
        if not 0 <= n <= needs[sku]:
            raise ValueError("Order outside its feasible range")
        level = opening[sku] + n
        if n:
            taken.append(bisect_right(samples[sku], level - 1))
        if n < needs[sku]:
            available.append(bisect_right(samples[sku], level))
    if taken and available and max(taken) > min(available):
        raise ValueError("An improving exchange is available")


def table(rows):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def replay(weeks, panel, cap_percent=100, *, record_ledger=True):
    cohort = frozen_cohort(panel)
    if not cohort:
        raise ValueError("No eligible products")
    base_cap = 2 * sum(sum(panel[s][:TRAIN]) for s in cohort) // TRAIN
    if cap_percent < 0:
        raise ValueError("Purchase allowance must be nonnegative")
    cap = base_cap * cap_percent // 100
    policies = ("uncapped", "proportional", "marginal", "trailing_proportional")
    rows = []
    summaries = []
    ledger = io.StringIO()
    entries = csv.writer(ledger, lineterminator="\n")
    entries.writerow(
        (
            "origin",
            "target",
            "policy",
            "sku",
            "opening",
            "stock_target",
            "ordered",
            "recorded_sales",
            "filled",
            "ending",
            "lost",
        )
    )
    for target in TARGETS:
        penalty = target // (100 - target)
        stock = {p: dict.fromkeys(cohort, 0) for p in policies}
        for i in origins(len(weeks))[1]:
            samples = {
                s: sorted(
                    a + b for a, b in zip(panel[s][: i - 1], panel[s][1:i], strict=True)
                )
                for s in cohort
            }
            k = (target * (i - 1) + 99) // 100 - 1
            quantiles = {s: samples[s][k] for s in cohort}
            recent = {s: recent_target(panel[s], i) for s in cohort}
            for policy in policies:
                targets = recent if policy == "trailing_proportional" else quantiles
                opening = stock[policy]
                needs = {s: max(0, targets[s] - opening[s]) for s in cohort}
                if policy == "marginal":
                    orders = marginal_orders(samples, opening, needs, cap)
                    certify(samples, opening, needs, orders, cap)
                elif policy == "uncapped":
                    orders = needs
                else:
                    orders = proportional(needs, cap)
                opening_total = sum(opening.values())
                filled = lost = 0
                for sku in cohort:
                    available = opening[sku] + orders[sku]
                    actual = sum(panel[sku][i : i + 2])
                    sales = min(available, actual)
                    if record_ledger:
                        entries.writerow(
                            (
                                weeks[i].isoformat(),
                                target,
                                policy,
                                sku,
                                opening[sku],
                                targets[sku],
                                orders[sku],
                                actual,
                                sales,
                                available - sales,
                                actual - sales,
                            )
                        )
                    filled += sales
                    lost += actual - sales
                    opening[sku] = available - sales
                ending = sum(opening.values())
                purchased = sum(orders.values())
                if opening_total + purchased != filled + ending:
                    raise ValueError("Stock balance failed")
                rows.append(
                    {
                        "origin": weeks[i].isoformat(),
                        "target": target,
                        "policy": policy,
                        "unit_cap": cap if policy != "uncapped" else "",
                        "requested": sum(needs.values()),
                        "purchased": purchased,
                        "opening": opening_total,
                        "filled": filled,
                        "lost": lost,
                        "ending": ending,
                        "cost": penalty * lost + ending,
                    }
                )
        for policy in policies:
            part = [r for r in rows if r["policy"] == policy and r["target"] == target]
            totals = {
                key: sum(r[key] for r in part)
                for key in ("purchased", "filled", "lost", "cost")
            }
            summaries.append(
                dict(
                    target=target,
                    policy=policy,
                    periods=len(part),
                    skus=len(cohort),
                    **totals,
                    period_end_stock_units=sum(r["ending"] for r in part),
                    final_stock=part[-1]["ending"],
                    cap_binding_periods=sum(r["requested"] > cap for r in part)
                    if policy != "uncapped"
                    else "",
                )
            )
    outputs = {
        "stock-path.csv": table(rows),
        "stock-summary.csv": table(summaries),
    }
    if record_ledger:
        outputs["stock-ledger.csv.gz"] = ledger.getvalue()
    return outputs


def capacity_sensitivity(weeks, panel, primary):
    rows = []
    for percent in (50, 75, 100, 125, 150, 200):
        run = (
            primary
            if percent == 100
            else replay(weeks, panel, cap_percent=percent, record_ledger=False)
        )
        paths = csv.DictReader(io.StringIO(run["stock-path.csv"]))
        unit_cap = next(row["unit_cap"] for row in paths if row["unit_cap"])
        for row in csv.DictReader(io.StringIO(run["stock-summary.csv"])):
            if row["policy"] != "uncapped":
                rows.append({"cap_percent": percent, "unit_cap": unit_cap, **row})
    return table(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--results-dir", type=Path, default=ROOT / "results")
    args = parser.parse_args()
    weeks, panel = read_panel(args.data_dir)
    outputs = replay(weeks, panel)
    outputs["capacity-sensitivity.csv"] = capacity_sensitivity(weeks, panel, outputs)
    if args.write:
        args.results_dir.mkdir(parents=True, exist_ok=True)
    for name, content in outputs.items():
        path = args.results_dir / name
        if name.endswith(".gz"):
            if args.write:
                with (
                    path.open("wb") as raw,
                    gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as fp,
                ):
                    fp.write(content.encode("utf-8"))
            else:
                with gzip.open(path, "rt", encoding="utf-8") as fp:
                    if fp.read() != content:
                        raise SystemExit(f"Stock replay differs in {name}")
            continue
        if args.write:
            path.write_text(content)
        elif content != path.read_text():
            raise SystemExit(f"Stock replay differs in {name}")
    print(outputs["stock-summary.csv"], end="")


if __name__ == "__main__":
    main()
