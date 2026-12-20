"""Check integer edit schedules against independent enumeration of all small orders."""

import unittest
from itertools import product

from tools.store_quotas.audit import allocations, apportion, coverage, ordered
from tools.store_quotas.edits import effect, steps
from tools.store_quotas.history import sequence


def feasible(n):
    return [
        (a, b, c, n - a - b - c)
        for a in range(n + 1)
        for b in range(n - a + 1)
        for c in range(n - a - b + 1)
    ]


class Quotas(unittest.TestCase):
    def test_all_small_orders_and_marginal_ties(self):
        # Compare every feasible allocation, not just neighbours of the proposed one.
        for n in range(1, 5):
            pool = feasible(n)
            for w in product(range(3), repeat=4):
                if not sum(w):
                    continue
                target = ordered(apportion(w, n))
                cost = {
                    x: sum((v * sum(w) - n * r) ** 2 for v, r in zip(x, w, strict=True))
                    for x in pool
                }
                for a in pool:
                    moves = {
                        x: sum(max(0, q - p) for p, q in zip(a, x, strict=True))
                        for x in pool
                    }
                    bounded = [
                        x
                        for x in pool
                        if all(
                            min(i, j) <= k <= max(i, j)
                            for i, j, k in zip(a, target, x, strict=True)
                        )
                    ]
                    path = steps(a, target, w)
                    self.assertEqual(len(path[0]), moves[target])
                    order = list(a)
                    for b in range(moves[target] + 1):
                        if b:
                            order[path[0][b - 1][1]] -= 1
                            order[path[1][b - 1][1]] += 1
                        minimum = min(cost[x] for x in pool if moves[x] <= b)
                        self.assertEqual(cost[tuple(order)], minimum)
                        options = [
                            x for x in bounded if cost[x] == minimum and moves[x] == b
                        ]
                        for y in ((1, 0, 2, 3), (0, 3, 1, 0)):
                            fills = [coverage(x, y) - coverage(a, y) for x in options]
                            self.assertEqual(
                                effect(path, b, y),
                                (
                                    coverage(order, y) - coverage(a, y),
                                    min(fills),
                                    max(fills),
                                ),
                            )
                    self.assertEqual(tuple(order), target)

    def test_outcomes_and_most_recent_review_are_unavailable(self):
        def sample(t):
            return {
                "start": t,
                "items": [
                    [0, 1, 15, 3, 0, 0, 0, 14, 0, 0, 2],
                    [0, 2, 22, 0, 0, 0, 0, 15, 0, 4, 2],
                ],
            }

        def caps(windows):
            return [
                (r["review"], r["mode"], r["rule"], r["cap"]) for r in sequence(windows)
            ]

        initial = caps([sample(t) for t in range(5)])
        for j in range(5):
            data = [sample(t) for t in range(5)]
            for t in range(j, 5):
                data[t]["items"][0][9] = 10000
                data[t]["items"][1][9] = 0
            altered = caps(data)
            self.assertEqual(
                [x for x in initial if x[0] <= j + 1],
                [x for x in altered if x[0] <= j + 1],
            )
            if j == 0:
                self.assertNotEqual(initial, altered)

    def test_duplicates_and_infeasible_changes(self):
        row = [0, 3, 15, 3, 0, 0, 0, 14, 0]
        with self.assertRaises(ValueError):
            allocations([row, row])
        with self.assertRaises(ValueError):
            steps([1, 1], [1, 0], [1, 0])
        with self.assertRaises(ValueError):
            steps([1, 0], [0, 1], [1, 0])
