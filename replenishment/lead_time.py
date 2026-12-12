"""Inventory-position decisions with deterministic supplier lead times on UCI sales."""

import argparse
from copy import deepcopy
from dataclasses import dataclass
from functools import cache
from itertools import accumulate, product

from .backtest import HORIZON, ROOT, TRAIN, frozen_cohort, origins, read_panel
from .inventory import certify, marginal_orders, proportional, table

RULES = ("recent", "two_week", "protected", "marginal")


@dataclass
class Inventory:
    on_hand: dict
    pipeline: list


def historical_windows(values, origin, width):
    """Only windows whose last observation precedes this order date enter the CDF."""
    if not 1 <= width <= origin <= len(values):
        raise ValueError("window is outside the available history")
    prefix = list(accumulate(values[:origin], initial=0))
    return sorted(prefix[j] - prefix[j - width] for j in range(width, origin + 1))


def review(state, panel, cohort, i, lead, allowance, penalty, rule, sample):
    received = state.pipeline.pop(0) if lead else dict.fromkeys(cohort, 0)
    position = {
        s: state.on_hand[s] + received[s] + sum(p[s] for p in state.pipeline)
        for s in cohort
    }
    width = HORIZON if rule == "two_week" else HORIZON + lead
    if rule == "recent":
        targets = {s: (width * sum(panel[s][i - 4 : i]) + 2) // 4 for s in cohort}
    else:
        distributions = sample(i, width)
        count = i - width + 1
        rank = (penalty * count + penalty) // (penalty + 1) - 1
        targets = {s: distributions[s][rank] for s in cohort}
    needs = {s: max(0, targets[s] - position[s]) for s in cohort}
    if rule == "marginal":
        ordered = marginal_orders(distributions, position, needs, allowance)
        certify(distributions, position, needs, ordered, allowance)
    else:
        ordered = proportional(needs, allowance)
    if lead:
        state.pipeline.append(ordered)
    else:
        received = ordered
    opening = sum(state.on_hand.values())
    filled = demand = 0
    for s in cohort:
        actual = sum(panel[s][i : i + HORIZON])
        available = state.on_hand[s] + received[s]
        served = min(available, actual)
        state.on_hand[s] = available - served
        filled += served
        demand += actual
    ending = sum(state.on_hand.values())
    receipts = sum(received.values())
    if opening + receipts != filled + ending:
        raise AssertionError("stock balance")
    return {
        "opening": opening,
        "purchased": sum(ordered.values()),
        "received": receipts,
        "demand": demand,
        "filled": filled,
        "lost": demand - filled,
        "ending": ending,
        "pipeline": sum(sum(p.values()) for p in state.pipeline),
        "cost": penalty * (demand - filled) + ending,
    }


def experiment(weeks, panel):
    cohort = frozen_cohort(panel)
    base = 2 * sum(sum(panel[s][:TRAIN]) for s in cohort) // TRAIN
    warm, test = origins(len(weeks))

    @cache
    def sample(i, width):
        return {s: historical_windows(panel[s], i, width) for s in cohort}

    rows, summary = [], []
    for lead, pct in product((0, 2, 4), (50, 100, 150)):
        cap = base * pct // 100
        zero = dict.fromkeys(cohort, 0)
        initial = Inventory(zero.copy(), [zero.copy() for _ in range(lead // HORIZON)])
        for i in warm:
            review(initial, panel, cohort, i, lead, cap, 4, "recent", sample)
        opening_pipeline = sum(sum(p.values()) for p in initial.pipeline)
        for penalty, rule in product((4, 19), RULES):
            state = deepcopy(initial)
            group = {
                "lead_weeks": lead,
                "cap_percent": pct,
                "unit_cap": cap,
                "penalty": penalty,
                "rule": rule,
            }
            batch = []
            pending = opening_pipeline
            for i in test:
                values = review(
                    state, panel, cohort, i, lead, cap, penalty, rule, sample
                )
                if (
                    pending + values["purchased"] - values["received"]
                    != values["pipeline"]
                ):
                    raise AssertionError("purchase pipeline balance")
                pending = values["pipeline"]
                batch.append(dict(**group, date=weeks[i].isoformat(), **values))
            rows.extend(batch)
            sums = {
                k: sum(r[k] for r in batch)
                for k in ("purchased", "received", "demand", "filled", "lost", "cost")
            }
            summary.append(
                dict(
                    **group,
                    opening=batch[0]["opening"],
                    opening_pipeline=opening_pipeline,
                    **sums,
                    ending=batch[-1]["ending"],
                    pipeline=pending,
                )
            )
    return {"lead-periods.csv": table(rows), "lead-summary.csv": table(summary)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    for name, content in experiment(*read_panel(ROOT / "data")).items():
        path = ROOT / "results" / name
        if args.write:
            path.write_text(content)
        elif path.read_text() != content:
            raise SystemExit(f"Recomputed results differ in {name}")
    print("Replayed 72 inventory policies across 576 held-out reviews.")


if __name__ == "__main__":
    main()
