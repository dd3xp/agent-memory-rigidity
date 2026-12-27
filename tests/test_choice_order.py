"""Check the placement counterexample by independent conditioning and signed totals."""

from collections import Counter
from pathlib import Path
import json
import unittest

from rigidity_benchmark import choice_order as co


class OrderTest(unittest.TestCase):
    def test_all_menus_and_routes(self):
        for k in (1, 2, 4, 8):
            original = co.board(k, False)
            changed = co.board(k, True)
            self.assertEqual([p for p in original if original[p] != changed[p]], [(0, 0)])
            for table in (original, changed):
                low = [p for p, price in table.items() if price == 22]
                self.assertEqual(Counter(i for i, j in low), {i: 8//k for i in range(1, k+1)})
                self.assertEqual(sorted(j for _, j in low), list(range(1, 9)))
                for order in co.ORDERS:
                    _, outcomes = co.flow(table, order)
                    for (i, j), price in table.items():
                        remaining = [table[i, z] if order == "row" else table[z, j] for z in range(9)]
                        gap = price-min(table.values())
                        second = max(price-x for x in remaining)
                        self.assertEqual(outcomes[i, j], dict(bill=price, total=gap,
                                                            first=gap-second, second=second))

    def test_identical_bills_opposite_early_differences(self):
        rows = [r for r in co.derive()["records"] if r["changed"]]
        self.assertEqual([r["row"]["repeat_minus_partial"]["first"] for r in rows],
                         [-44, -24, 16, 96])
        for row in rows:
            self.assertEqual((row["plans"], row["cheaper"]), (81, 8))
            for order in co.ORDERS:
                s = row[order]
                self.assertEqual(s["repeat_minus_partial"]["total"], -64)
                self.assertEqual(s["groups"]["alternative"]["total"], 0)
                self.assertEqual(s["groups"]["all_nonzero"]["total"], 1120)
                self.assertEqual(s["groups"]["all_plans"]["total"], 1452)
            self.assertEqual(row["column"]["repeat_minus_partial"]["second"], -64)

    def test_stable_control(self):
        for row in co.derive()["records"]:
            if row["changed"]:
                continue
            self.assertEqual(row["cheaper"], 0)
            for order in co.ORDERS:
                s = row[order]
                self.assertEqual(s["groups"]["repeat"]["total"], 0)
                self.assertEqual(s["optimal_starts"], 1)
                self.assertEqual(s["repeat_minus_partial"]["total"], -192)

    def test_relabeling_and_transpose(self):
        for k in co.LEVELS:
            table = co.board(k, True)
            flipped = {(j, i): v for (i, j), v in table.items()}
            self.assertEqual(co.flow(table, "row")[0], co.flow(flipped, "column")[0])
            renamed = {(0 if not i else 9-i, j): v for (i, j), v in table.items()}
            for order in co.ORDERS:
                for group in ("partial", "all_nonzero", "all_plans", "repeat"):
                    self.assertEqual(co.summarize(renamed, order)["groups"][group],
                                     co.summarize(table, order)["groups"][group])

    def test_published_counts(self):
        folder = Path(__file__).resolve().parents[1]/"research"/"benchmark-results"
        saved = json.loads((folder/"identification-controls"/"choice-order"/"exact.json").read_bytes())
        self.assertEqual(saved, co.derive())
        with self.assertRaises(ValueError):
            co.board(3, True)
        with self.assertRaises(ValueError):
            co.flow({(0, 0): 34}, "row")
