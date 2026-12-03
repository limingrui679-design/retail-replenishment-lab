import csv
import gzip
import io
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from replenishment.inventory import replay
from replenishment.stock_audit import check_ledger, floor_for, reference_orders


class StockAuditTests(unittest.TestCase):
    def test_prefix_deficit(self):
        self.assertEqual(floor_for([12, 0, 12], 8), 4)
        self.assertEqual(floor_for([0, 16, 8], 8), 0)
        self.assertEqual(floor_for([12, 14, 9], 8), 11)

    def test_recent_policy_uses_own_history_and_ignores_future_sales(self):
        start = date(2020, 1, 6)
        weeks = [start + timedelta(weeks=i) for i in range(40)]
        panel = {"x": [6, 0, 0, 0] * 10, "y": [2, 0, 0, 0] * 10}
        panel["x"][32:36] = [2, 4, 0, 1]

        def first_decisions():
            result = replay(weeks, panel)
            return [
                (r["policy"], r["sku"], r["stock_target"], r["ordered"])
                for r in csv.DictReader(io.StringIO(result["stock-ledger.csv.gz"]))
                if r["origin"] == weeks[36].isoformat()
            ]

        before = first_decisions()
        self.assertIn(("trailing_proportional", "x", "4", "3"), before)
        panel["x"][36:38] = [100, 300]
        self.assertEqual(before, first_decisions())

    def test_oracle_orders_and_tampering(self):
        self.assertEqual(
            reference_orders("proportional", 1, {"a": 2, "b": 2}, {"a": 0, "b": 0}, {}),
            {"a": 1, "b": 0},
        )
        first = date(2021, 1, 4)
        weeks = [first + timedelta(weeks=i) for i in range(40)]
        panel = {"10000": [2, 0, 3, 0] * 10, "20000": [0, 1, 0, 1] * 10}
        outputs = replay(weeks, panel)
        with (
            tempfile.TemporaryDirectory() as folder,
            patch(
                "replenishment.stock_audit.read_panel",
                return_value=(first, len(weeks), panel),
            ),
        ):
            root = Path(folder)
            for name, content in outputs.items():
                if name.endswith(".gz"):
                    with gzip.open(root / name, "wt") as fp:
                        fp.write(content)
                else:
                    (root / name).write_text(content)
            self.assertEqual(check_ledger(root, root)[2], 32)
            path = root / "stock-ledger.csv.gz"
            with gzip.open(path, "rt") as fp:
                rows = list(csv.DictReader(fp))
            rows[-1]["ordered"] = str(int(rows[-1]["ordered"]) + 1)
            with gzip.open(path, "wt") as fp:
                writer = csv.DictWriter(fp, fieldnames=rows[0])
                writer.writeheader()
                writer.writerows(rows)
            with self.assertRaisesRegex(ValueError, "SKU ledger disagrees"):
                check_ledger(root, root)
