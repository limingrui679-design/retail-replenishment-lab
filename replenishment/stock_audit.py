"""Independently verify the inventory ledger against historical sales and integer allocations."""

import argparse
import csv
import gzip
import io
from bisect import bisect_right
from collections import Counter
from datetime import timedelta
from fractions import Fraction
from itertools import groupby, pairwise
from pathlib import Path

from .verify import ROOT, read_panel, require

POLICIES = ("uncapped", "proportional", "marginal", "trailing_proportional")


def reference_orders(policy, cap, target, opening, history):
    """Use exact proportional quotas or sort empirical marginal-value segments globally."""
    need = {s: max(target[s] - opening[s], 0) for s in target}
    total = sum(need.values())
    if policy == "uncapped" or total <= cap:
        return need
    if policy != "marginal":
        quotas = {s: Fraction(n * cap, total) for s, n in need.items()}
        orders = {s: q.numerator // q.denominator for s, q in quotas.items()}
        remainder = sorted(orders, key=lambda s: (orders[s] - quotas[s], s))
        for sku in remainder[: cap - sum(orders.values())]:
            orders[sku] += 1
        return orders
    # Every interval [a,b) offers b-a equal-value units at cumulative rank F(a).
    segments = []
    for sku, quantity in need.items():
        if not quantity:
            continue
        start, stop = opening[sku], target[sku]
        observed = history[sku]
        knots = sorted({start, stop, *(v for v in observed if start < v < stop)})
        for a, b in pairwise(knots):
            segments.append((bisect_right(observed, a), sku, b - a))
    orders = dict.fromkeys(need, 0)
    remaining = cap
    for _, sku, width in sorted(segments):
        assigned = min(remaining, width)
        orders[sku] += assigned
        remaining -= assigned
        if not remaining:
            break
    return orders


def floor_for(demand, cap):
    """Maximum prefix deficit, a lower bound on the number of lost units."""
    deficit = largest = 0
    for units in demand:
        deficit += units - cap
        largest = max(largest, deficit)
    return largest


def read_keyed(path, keys):
    with path.open() as fp:
        reader = csv.DictReader(fp)
        result = {}
        for r in reader:
            key = tuple(r[k] for k in keys)
            require(key not in result, f"duplicate summary cell {key}")
            result[key] = r
    return result


def check_ledger(data, results):
    first, n, cohort = read_panel(data)
    origins = list(range(36, n - 1, 2))
    cap = sum(sum(weekly[:24]) for weekly in cohort.values()) // 12
    skus = set(cohort)
    paths = read_keyed(results / "stock-path.csv", ("target", "origin", "policy"))
    summaries = read_keyed(results / "stock-summary.csv", ("target", "policy"))
    history = {
        i: {s: sorted(x + y for x, y in pairwise(w[:i])) for s, w in cohort.items()}
        for i in origins
    }
    demand = [sum(sum(w[i : i + 2]) for w in cohort.values()) for i in origins]
    counter = 0
    with gzip.open(results / "stock-ledger.csv.gz", "rt") as fp:
        groups = groupby(
            csv.DictReader(fp), key=lambda r: (r["target"], r["origin"], r["policy"])
        )
        for target, short_cost in ((80, 4), (95, 19)):
            stock = {p: dict.fromkeys(cohort, 0) for p in POLICIES}
            totals = {p: Counter() for p in POLICIES}
            for i in origins:
                date = (first + timedelta(weeks=i)).isoformat()
                hist = history[i]
                # First quantity whose empirical CDF reaches the newsvendor fractile.
                quantile = {
                    s: xs[(len(xs) * target - 1) // 100] for s, xs in hist.items()
                }
                recent = {s: (sum(w[i - 4 : i]) + 1) // 2 for s, w in cohort.items()}
                for p in POLICIES:
                    ident, observations = next(groups, ((), ()))
                    require(
                        ident == (str(target), date, p),
                        f"missing or misplaced ledger cell {target}, {date}, {p}",
                    )
                    previous = stock[p]
                    desired = recent if p == "trailing_proportional" else quantile
                    expected = reference_orders(p, cap, desired, previous, hist)
                    next_stock = {}
                    t = Counter()
                    for row in observations:
                        s = row["sku"]
                        require(
                            s in skus and s not in next_stock, f"unexpected SKU {s}"
                        )
                        buy, opening = expected[s], previous[s]
                        sales = sum(cohort[s][i : i + 2])
                        filled = min(sales, opening + buy)
                        ending, lost = opening + buy - filled, sales - filled
                        fields = (opening, desired[s], buy, sales, filled, ending, lost)
                        actual = tuple(
                            int(row[k])
                            for k in (
                                "opening",
                                "stock_target",
                                "ordered",
                                "recorded_sales",
                                "filled",
                                "ending",
                                "lost",
                            )
                        )
                        require(
                            fields == actual, f"SKU ledger disagrees for {ident} {s}"
                        )
                        t.update(
                            {
                                "opening": opening,
                                "requested": max(desired[s] - opening, 0),
                                "purchased": buy,
                                "filled": filled,
                                "lost": lost,
                                "ending": ending,
                                "cost": ending + short_cost * lost,
                            }
                        )
                        next_stock[s] = ending
                        counter += 1
                    require(next_stock.keys() == skus, f"incomplete ledger for {ident}")
                    report = paths.pop(ident)
                    require(
                        all(t[k] == int(report[k]) for k in t),
                        f"period totals disagree for {ident}",
                    )
                    require(
                        report["unit_cap"] == ("" if p == "uncapped" else str(cap)),
                        "wrong primary cap",
                    )
                    t["binding"] = int(t["requested"] > cap)
                    totals[p].update(t)
                    stock[p] = next_stock
            for p in POLICIES:
                report = summaries.pop((str(target), p))
                t = totals[p]
                require(
                    all(
                        int(report[k]) == t[k]
                        for k in ("purchased", "filled", "lost", "cost")
                    ),
                    "stock summary totals differ",
                )
                require(
                    int(report["periods"]) == len(origins)
                    and int(report["skus"]) == len(skus)
                    and int(report["period_end_stock_units"]) == t["ending"]
                    and int(report["final_stock"]) == sum(stock[p].values()),
                    "inventory summary dimensions or balances differ",
                )
                require(
                    report["cap_binding_periods"]
                    == ("" if p == "uncapped" else str(t["binding"])),
                    "incorrect cap-binding period count",
                )
        require(
            next(groups, None) is None and not paths and not summaries,
            "unexpected extra inventory cells",
        )
    return demand, cap, counter


def capacity_reference(demand, cap, results):
    sensitivity = read_keyed(
        results / "capacity-sensitivity.csv", ("cap_percent", "target", "policy")
    )
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(
        (
            "cap_percent",
            "unit_cap",
            "recorded_sales",
            "unavoidable_lost_units_at_least",
            "cost_floor_4_to_1",
            "cost_floor_19_to_1",
            "demand_at_least_cap_every_period",
        )
    )
    for pct in (50, 75, 100, 125, 150, 200):
        available = cap * pct // 100
        floor = floor_for(demand, available)
        writer.writerow(
            (
                pct,
                available,
                sum(demand),
                floor,
                4 * floor,
                19 * floor,
                int(all(q >= available for q in demand)),
            )
        )
        for target, b in ((80, 4), (95, 19)):
            for policy in POLICIES[1:]:
                row = sensitivity.pop((str(pct), str(target), policy))
                require(
                    int(row["unit_cap"]) == available
                    and int(row["lost"]) >= floor
                    and int(row["filled"]) + int(row["lost"]) == sum(demand)
                    and int(row["cost"])
                    == b * int(row["lost"]) + int(row["period_end_stock_units"]),
                    "capacity results violate the demand or cost bound",
                )
    require(not sensitivity, "unknown capacity sensitivity cells")
    return stream.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "data")
    parser.add_argument("--results", type=Path, default=ROOT / "results")
    parser.add_argument("--write-floor", action="store_true")
    args = parser.parse_args()
    demand, cap, rows = check_ledger(args.data, args.results)
    content = capacity_reference(demand, cap, args.results)
    path = args.results / "capacity-floor.csv"
    if args.write_floor:
        path.write_text(content)
    else:
        require(path.read_text() == content, "capacity bound file differs")
    print(
        f"Verified {rows:,} individual inventory decisions and all six purchasing bounds."
    )


if __name__ == "__main__":
    main()
