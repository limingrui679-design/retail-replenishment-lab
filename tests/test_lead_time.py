import unittest
from copy import deepcopy

from replenishment.lead_time import Inventory, historical_windows, review


class LeadTimeTest(unittest.TestCase):
    def test_order_waits_two_reviews_and_uses_in_transit_stock(self):
        panel = {"A": [5] * 32}
        cohort = ["A"]
        state = Inventory({"A": 0}, [{"A": 0}, {"A": 0}])

        def act(i):
            return review(state, panel, cohort, i, 4, 100, 19, "recent", None)

        first, second, third = [act(i) for i in (24, 26, 28)]
        self.assertEqual(
            (first["purchased"], first["filled"], first["pipeline"]), (30, 0, 30)
        )
        self.assertEqual((second["purchased"], second["received"]), (0, 0))
        self.assertEqual(
            (third["purchased"], third["received"], third["filled"]), (0, 30, 10)
        )

    def test_unseen_sales_cannot_change_the_order(self):
        hist = {"A": [5] * 32}
        counter = deepcopy(hist)
        counter["A"][24] += 9

        def run(panel):
            state = Inventory({"A": 0}, [{"A": 2}])

            def sample(i, width):
                return {"A": historical_windows(panel["A"], i, width)}

            r = review(state, panel, ["A"], 24, 2, 100, 19, "marginal", sample)
            return r

        self.assertEqual(run(hist)["purchased"], run(counter)["purchased"])
        self.assertNotEqual(run(hist)["demand"], run(counter)["demand"])
