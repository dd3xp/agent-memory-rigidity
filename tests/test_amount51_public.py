import json
from pathlib import Path
import runpy
import unittest


FOLDER = Path(__file__).resolve().parents[1]/"research/benchmark-results/release-v51-amount-aid"
check = runpy.run_path(str(FOLDER/"check_tables.py"))["reconcile"]


def data():
    return json.loads((FOLDER/"aggregates.json").read_bytes())


class PublicAmountTests(unittest.TestCase):
    def test_rebuild(self):
        self.assertEqual(check(data()), dict(gained=1, lost=1, net_exact=1, gate=False, added=0))

    def test_corruption(self):
        paths = [
            ("primary", "net_exact"), ("primary", "net_joint"),
            ("by_price_and_hint", 2, "facts", "failure_work"),
            ("by_price_and_hint", 0, "caps", 4, "facts_only"),
            ("by_price_and_hint", 2, "common_gap"),
            ("by_price_and_hint", 3, "procedure", "delivered_work"),
            ("joint_changes_by_price", 0, "matrix", 2, 1),
            ("changed_price_components", 0, "costs", "costly_old", "paid_gap"),
        ]
        for path in paths:
            with self.subTest(path=path):
                rows = data()
                row = rows
                for k in path[:-1]:
                    row = row[k]
                row[path[-1]] = 0 if path[-1] == "failure_work" else row[path[-1]] + 1
                with self.assertRaises(ValueError):
                    check(rows)
