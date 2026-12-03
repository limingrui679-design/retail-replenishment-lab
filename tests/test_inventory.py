import csv
import io
import itertools
import random
import unittest
from datetime import date, timedelta

from replenishment.inventory import certify, marginal_orders, proportional, replay


def empirical_loss(orders, samples, opening, penalty):
    return sum(
        penalty * max(d - opening[s] - orders[j], 0)
        + max(opening[s] + orders[j] - d, 0)
        for j, (s, history) in enumerate(samples.items())
        for d in history
    )


class AllocationTest(unittest.TestCase):
    def test_policy_matches_exhaustive_empirical_loss(self):
        rng = random.Random(20261203)
        for penalty in (4, 19):
            for _ in range(100):
                samples = {s: sorted(rng.choices(range(7), k=6)) for s in "ABC"}
                opening = {s: rng.randrange(5) for s in samples}
                k = (len(samples["A"]) * penalty + penalty) // (penalty + 1) - 1
                needs = {s: max(0, h[k] - opening[s]) for s, h in samples.items()}
                cap = rng.randrange(9)
                orders = marginal_orders(samples, opening, needs, cap)
                certify(samples, opening, needs, orders, cap)
                feasible = [
                    x
                    for x in itertools.product(*(range(n + 1) for n in needs.values()))
                    if sum(x) <= cap
                ]
                self.assertEqual(
                    empirical_loss(list(orders.values()), samples, opening, penalty),
                    min(empirical_loss(x, samples, opening, penalty) for x in feasible),
                )

    def test_proportional_whole_units_and_ties(self):
        self.assertEqual(proportional({"b": 3, "a": 3}, 1), {"a": 1, "b": 0})
        self.assertEqual(proportional({"a": 0}, 0), {"a": 0})
        self.assertEqual(proportional({"a": 1}, 8), {"a": 1})

    def test_carryover_conservation_and_future_sales(self):
        weeks = [date(2011, 1, 3) + timedelta(weeks=i) for i in range(42)]
        panel = {
            "x": [3 if i % 3 == 0 else 0 for i in range(42)],
            "y": [8 if i % 5 == 0 else 0 for i in range(42)],
        }

        def output():
            return list(
                csv.DictReader(io.StringIO(replay(weeks, panel)["stock-path.csv"]))
            )

        before = output()
        for row in before:
            self.assertEqual(
                int(row["opening"]) + int(row["purchased"]),
                int(row["filled"]) + int(row["ending"]),
            )
            if row["unit_cap"]:
                self.assertLessEqual(int(row["purchased"]), int(row["unit_cap"]))
        panel["x"][-1] += 1000
        after = output()
        for old, new in zip(before, after, strict=True):
            if old["origin"] < weeks[-2].isoformat():
                self.assertEqual(old, new)
            self.assertEqual(old["purchased"], new["purchased"])
