import csv
import io
import math
import unittest
from collections import defaultdict
from datetime import date, timedelta
from fractions import Fraction
from itertools import pairwise

from replenishment.backtest import (
    POOL_WEIGHTS,
    TARGETS,
    HistoricalDistribution,
    choose_weights,
    evaluate,
    frozen_cohort,
    gap_sensitivity,
    loss,
    origins,
)


class BacktestTests(unittest.TestCase):
    def test_integer_quantiles_match_explicit_peer_distributions(self):
        panel = {
            "a": [1, 0, 0, 7, 0, 2],
            "b": [0, 1, 0, 0, 2, 11],
            "c": [0, 0, 20, 0, 20, 0],
        }
        hist = HistoricalDistribution(panel, sorted(panel), 6)
        pairs = {
            sku: [x + y for x, y in pairwise(series)] for sku, series in panel.items()
        }
        # An explicit rational PMF transports each of the two other items independently.
        for sku, own in pairs.items():
            for weight in POOL_WEIGHTS:
                mass = defaultdict(Fraction)
                for val in own:
                    mass[val] += Fraction(100 - weight, 100 * len(own))
                for peer, vals in pairs.items():
                    if peer == sku:
                        continue
                    for val in vals:
                        order = math.ceil(Fraction(val * sum(own), sum(vals)))
                        mass[order] += Fraction(weight, 100 * 2 * len(vals))
                for target in TARGETS:
                    wanted = next(
                        q
                        for q in sorted(mass)
                        if sum(m for k, m in mass.items() if k <= q)
                        >= Fraction(target, 100)
                    )
                    self.assertEqual(
                        hist.quantiles(sku, [(target, weight)])[target, weight], wanted
                    )

    def test_gap_skips_whole_windows_without_stitching_calendar_weeks(self):
        # A missing fourth week excludes the two adjacent windows. The second
        # and fifth week are still separated in calendar time.
        panel = {"a": [0, 3, 5, 0, 8, 1], "b": [2, 1, 4, 0, 6, 0]}
        h = HistoricalDistribution(panel, sorted(panel), 6, excluded_weeks={3})
        self.assertEqual(h.h, 3)
        self.assertEqual(h.items, {"a": [3, 8, 9], "b": [3, 5, 6]})
        self.assertEqual(h.scales, {"a": 20, "b": 14})
        self.assertEqual(h.cumulative[-1], 6)

    def test_gap_sensitivity_preserves_decision_denominators_and_nonhistory_baselines(
        self,
    ):
        size = 40
        weeks = [date(2010, 12, 6) + timedelta(weeks=t) for t in range(size)]
        panel = {
            "a": [4 if t % 4 == 0 else 0 for t in range(size)],
            "b": [8 if t % 3 == 1 else 0 for t in range(size)],
        }
        primary = evaluate(weeks, panel)
        rows = list(
            csv.DictReader(io.StringIO(gap_sensitivity(weeks, panel, primary).decode()))
        )
        self.assertEqual(len(rows), 8)
        for row in rows:
            self.assertEqual(int(row["decisions"]), 4)
            if row["method"] in {"zero", "trailing_mean"}:
                self.assertEqual(int(row["loss_change"]), 0)
            self.assertEqual(
                bool(row["gap_pool_weight"]), row["method"] == "pooled_quantile"
            )

    def test_origin_gate_and_costs(self):
        calibration, holdout = origins(51)
        self.assertEqual(list(calibration), [24, 26, 28, 30, 32, 34])
        self.assertEqual(list(holdout), [36, 38, 40, 42, 44, 46, 48])
        self.assertEqual(loss(5, 2, 80), 12)
        self.assertEqual(loss(5, 2, 95), 57)
        self.assertEqual(loss(2, 5, 95), 3)
        tied = {(q, w): 4 for q in TARGETS for w in POOL_WEIGHTS}
        self.assertEqual(choose_weights(tied), {80: 0, 95: 0})

    def test_future_changes_do_not_change_cohort_calibration_or_first_orders(self):
        size = 40
        weeks = [date(2020, 1, 6) + timedelta(weeks=t) for t in range(size)]
        panel = {
            "a": [1 if t % 3 == 0 else 0 for t in range(size)],
            "b": [5 if t % 4 == 0 else 0 for t in range(size)],
            "late": [9 if t >= 24 else 0 for t in range(size)],
        }
        revised = {
            k: [value if t < 36 else value + 9 for t, value in enumerate(row)]
            for k, row in panel.items()
        }
        self.assertEqual(frozen_cohort(revised), ["a", "b"])
        before, after = [evaluate(weeks, x) for x in [panel, revised]]
        self.assertEqual(before["calibration.csv"], after["calibration.csv"])

        def decisions(results):
            return [
                row
                for row in csv.DictReader(
                    io.StringIO(results["decisions.csv.gz"].decode())
                )
                if row["origin"] == weeks[36].isoformat()
            ]

        prior, changed = decisions(before), decisions(after)
        self.assertEqual(len(prior), 16)
        for x, y in zip(prior, changed, strict=True):
            self.assertEqual(x["order_units"], y["order_units"])
            self.assertNotEqual(x["actual"], y["actual"])

    def test_exact_mass_boundary_includes_atom(self):
        panel = {"a": [0, 0, 0, 0, 0, 5], "b": [0, 0, 0, 0, 0, 200]}
        h = HistoricalDistribution(panel, sorted(panel), 6)
        for sku in panel:
            self.assertEqual(h.quantiles(sku, [(80, 25)])[(80, 25)], 0)


if __name__ == "__main__":
    unittest.main()
