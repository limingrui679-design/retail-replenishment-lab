import csv
import io
import unittest
from fractions import Fraction

from replenishment.verify import (
    PeerOracle,
    brute_item,
    cost,
    learning_samples,
    paired_csv,
    unique_index,
)


class OracleTests(unittest.TestCase):
    def test_missing_week_is_excluded_without_joining_its_neighbours(self):
        self.assertEqual(learning_samples([1, 1, 9, 0, 20, 3], 6, {3}), [2, 10, 23])

    def test_brute_item_breaks_ties_at_lowest_feasible_stock(self):
        self.assertEqual(brute_item([0, 0, 0, 0, 3], 4), 0)
        self.assertEqual(brute_item([0, 0, 0, 0, 3], 19), 3)

    def test_rational_peer_oracle_matches_explicit_cost_grid(self):
        # Different volumes, repeated atoms, and an integer threshold after transport.
        histories = {"A": [0, 1, 2, 8], "B": [0, 0, 0, 17], "C": [0, 2, 2, 2]}
        oracle = PeerOracle(histories)
        for sku, history in histories.items():
            other = [
                Fraction(y * sum(history), sum(h))
                for peer, h in histories.items()
                if peer != sku
                for y in h
            ]
            # Stock units use the ceil-transported observation on the decision lattice.
            peer_samples = [-(-v.numerator // v.denominator) for v in other]
            for penalty in (4, 19):
                result = oracle.all_orders(
                    sku, penalty, brute_item(history, penalty), range(5)
                )
                for w in range(5):

                    def weighted_cost(
                        s,
                        w=w,
                        penalty=penalty,
                        history=history,
                        peer_samples=peer_samples,
                    ):
                        return (4 - w) * sum(
                            cost(x, s, penalty) for x in history
                        ) * len(peer_samples) + w * sum(
                            cost(x, s, penalty) for x in peer_samples
                        ) * len(history)

                    expected = min(
                        range(1 + max(history + peer_samples)), key=weighted_cost
                    )
                    self.assertEqual(result[w], expected, (sku, penalty, w))

    def test_paired_leaveout_denominators_and_direction(self):
        period = {
            ("0.80", "2020-01-01"): {"item_quantile": 100, "pooled_quantile": 90},
            ("0.80", "2020-01-15"): {"item_quantile": 50, "pooled_quantile": 70},
        }
        rows = list(csv.DictReader(io.StringIO(paired_csv(period, 10, 2))))
        self.assertEqual([r["pooled_minus_item"] for r in rows], ["-10", "20"])
        self.assertEqual(
            [r["other_mean_pooled_minus_item"] for r in rows], ["2.000000", "-1.000000"]
        )

    def test_duplicate_facts_cannot_mask_a_missing_sku(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            unique_index([{"id": "A"}, {"id": "A"}], lambda row: row["id"])
