import unittest
from datetime import date, datetime

from replenishment.prepare import aggregate, complete_calendar, disposition


class PanelConstructionTests(unittest.TestCase):
    def test_disjoint_filtering_and_complete_weeks(self):
        def sale(
            day,
            invoice=123456,
            stock=" 12345a ",
            q=2,
            price=1,
            country="United Kingdom",
        ):
            return (
                invoice,
                stock,
                None,
                q,
                datetime.fromisoformat(day),
                price,
                None,
                country,
            )

        rows = [
            sale("2020-01-01"),
            sale("2020-01-06"),
            sale("2020-01-07"),
            sale("2020-01-08", invoice="C123456", q=-2),
            sale("2020-01-09", stock="POST"),
            sale("2020-01-10", price=0),
            sale("2020-01-11", country="France"),
            sale("2020-01-15", q=0),
            sale("2020-01-27"),
        ]
        panel, audit = aggregate(rows)
        self.assertEqual(panel, [("2020-01-06", "12345A", 4)])
        self.assertEqual(audit["complete_weeks"], 3)
        self.assertEqual(
            audit["weeks_without_eligible_sales"], ["2020-01-13", "2020-01-20"]
        )
        self.assertEqual(audit["weeks_without_any_source_rows"], ["2020-01-20"])
        self.assertEqual(audit["row_disposition"]["partial_week"], 2)
        self.assertEqual(sum(audit["row_disposition"].values()), len(rows))

    def test_week_edges_and_invoice_conventions(self):
        pair = date(2020, 1, 6), date(2020, 1, 12)
        self.assertEqual(complete_calendar(*pair), (pair[0], pair[0]))
        self.assertEqual(
            disposition("A12345", "12345", 1, 1, "United Kingdom"), "non_sales_invoice"
        )
        self.assertEqual(
            disposition("123456", "12345", 1, 1, "United Kingdom"), "included"
        )
        with self.assertRaises(ValueError):
            disposition("123456", "12345", 0.5, 1, "United Kingdom")


if __name__ == "__main__":
    unittest.main()
