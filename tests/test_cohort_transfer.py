import gzip
import json
import unittest

from tools.cohort_transfer.audit import HERE, slice_window
from tools.tie_sensitivity.audit import freeze


class NewCohorts(unittest.TestCase):
    def test_no_future_fields_in_decisions(self):
        with gzip.open(HERE / "windows.json.gz", "rt") as f:
            window = json.load(f)["windows"][0]
        sparse = slice_window(window, 1, 3)
        first = freeze([row[:9] for row in sparse["items"]])
        for row in window["items"]:
            row[9] += 100
        again = slice_window(window, 1, 3)
        self.assertEqual(first, freeze([row[:9] for row in again["items"]]))
        self.assertEqual(
            [r[1] for r in sparse["items"]], [r[1] for r in again["items"]]
        )

    def test_frequency_boundaries(self):
        rows = [[1, i, i, 0, 0, 0, 0, 1, 1, 100, i] for i in (1, 3, 4, 12, 13, 24)]

        def selected(low, high):
            return [
                r[-1]
                for r in slice_window({"items": rows, "start": "test"}, low, high)[
                    "items"
                ]
            ]

        self.assertEqual(selected(1, 3), [1, 3])
        self.assertEqual(selected(4, 12), [4, 12])
        self.assertEqual(selected(1, 24), [1, 3, 4, 12, 13, 24])
        rows.append(rows[0])
        with self.assertRaises(ValueError):
            selected(1, 24)
