"""Pick an ordering rule using the first four reviews and restart every candidate at the same inventory."""

import csv
import sys
from collections import Counter
from copy import deepcopy
from functools import cache
from itertools import product

from .lead_time import (
    HORIZON,
    ROOT,
    RULES,
    TRAIN,
    Inventory,
    frozen_cohort,
    historical_windows,
    origins,
    read_panel,
    review,
)


def experiment():
    weeks, panel = read_panel(ROOT / "data")
    products = frozen_cohort(panel)
    base = HORIZON * sum(sum(panel[p][:TRAIN]) for p in products) // TRAIN
    warm, held = origins(len(weeks))
    early, later = held[:4], held[4:]
    assert weeks[early[-1] + HORIZON - 1] < weeks[later[0]]

    @cache
    def sample(i, width):
        return {p: historical_windows(panel[p], i, width) for p in products}

    for lead, pct, penalty in product((0, 2, 4), (50, 100, 150), (4, 19)):
        cap = base * pct // 100
        zero = dict.fromkeys(products, 0)
        start = Inventory(zero.copy(), [zero.copy() for _ in range(lead // HORIZON)])

        def replay(state, dates, rule, lead=lead, cap=cap, penalty=penalty):
            totals = Counter()
            for i in dates:
                totals.update(
                    review(state, panel, products, i, lead, cap, penalty, rule, sample)
                )
            return totals

        replay(start, warm, "recent")
        training_cost = {r: replay(deepcopy(start), early, r)["cost"] for r in RULES}
        winner = min(RULES, key=training_cost.get)
        # The incumbent ran the live inventory throughout calibration. Its stock and outstanding orders transfer.
        replay(start, early, "recent")
        later_cost = {r: replay(deepcopy(start), later, r)["cost"] for r in RULES}
        best = min(RULES, key=later_cost.get)
        yield {
            "scenario": f"{lead}wk / {pct}% / {penalty}:1",
            "selected": winner,
            "incumbent_cost": later_cost["recent"],
            "selected_cost": later_cost[winner],
            "hindsight_rule": best,
            "hindsight_cost": later_cost[best],
            "gain_vs_recent": later_cost["recent"] - later_cost[winner],
            "regret": later_cost[winner] - later_cost[best],
            "start": weeks[later[0]],
            "opening_units": sum(start.on_hand.values()),
            "open_orders": sum(sum(batch.values()) for batch in start.pipeline),
        }


if __name__ == "__main__":
    rows = list(experiment())
    out = csv.DictWriter(sys.stdout, rows[0], lineterminator="\n")
    out.writeheader()
    out.writerows(rows)
