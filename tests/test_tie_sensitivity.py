"""Independent small allocation oracle and separation of decision and outcome data."""

import itertools
import unittest
from fractions import Fraction
from unittest.mock import patch

from tools.tie_sensitivity import audit


def brute_force(weights, units):
    """Try every possible priority order. First permutation is the source order."""
    quotas = [Fraction(w * units, sum(weights)) for w in weights]
    leftovers = units - sum(map(int, quotas))
    remainders = [q % 1 for q in quotas]
    for priority in itertools.permutations(range(len(weights))):
        winners = sorted(priority, key=remainders.__getitem__, reverse=True)[:leftovers]
        yield [int(q) + (i in winners) for i, q in enumerate(quotas)]


class TieAuditTest(unittest.TestCase):
    def test_all_priority_orders_agree_with_closed_form(self):
        for weights in itertools.product(range(4), repeat=3):
            if not sum(weights):
                continue
            for units in range(7):
                allocations = list(brute_force(weights, units))
                plan = audit.apportion(weights, units)
                self.assertEqual(sum(plan.fixed) + plan.seats, units)
                for demand in itertools.product((0, 1, 3), repeat=3):
                    fills = [
                        sum(min(n, d) for n, d in zip(a, demand)) for a in allocations
                    ]
                    result = audit.score(plan, demand)
                    self.assertEqual(
                        (result["original"], result["min"], result["max"]),
                        (fills[0], min(fills), max(fills)),
                        (weights, units, demand),
                    )

    def test_independent_priorities_are_a_conservative_bound_for_shared_ties(self):
        # Identical rules cancel with a common priority. Independent priorities
        # can send the only unit to different items, widening the interval.
        candidates = [a[1] for a in brute_force((1, 1, 1), 1)]
        differences = [x - y for x in candidates for y in candidates]
        result = audit.score(audit.apportion((1, 1, 1), 1), [0, 1, 0])
        delta = audit.contrast({"sales": result, "rounded": result})["rounded"]
        self.assertEqual(
            delta, {"original": 0, "min": min(differences), "max": max(differences)}
        )
        self.assertEqual((delta["min"], delta["max"]), (-1, 1))

    def test_future_columns_unavailable_until_all_six_orders_are_frozen(self):
        history = [[0, i, 12 + i, 1, 0, i, 0, 2, 0] for i in range(3)]
        decisions = []
        freeze = audit.freeze

        def record(rows):
            self.assertEqual(rows, history)
            plans = freeze(rows)
            decisions.append(plans)
            return plans

        class GuardedRow:
            def __init__(self, row, future):
                self.row = row
                self.future = future
                self.pending = len(decisions)

            def __getitem__(self, key):
                if key == 9 and len(decisions) > self.pending:
                    return self.future
                if key == slice(None, 9) or key == 8:
                    return self.row[key]
                raise AssertionError(
                    "future data read before ordering or availability flag used"
                )

        with patch.object(audit, "freeze", side_effect=record):
            results = [
                audit.review(
                    {"start": "test", "items": [GuardedRow(r, y) for r in history]}
                )
                for y in (0, 100)
            ]
        self.assertEqual(decisions[0], decisions[1])
        self.assertNotEqual(results[0]["fixed"]["fills"], results[1]["fixed"]["fills"])
        self.assertEqual(audit.apportion([0, 0], 0).fixed, (0, 0))
        with self.assertRaises(ValueError):
            audit.apportion([0, 0], 1)


if __name__ == "__main__":
    unittest.main()
