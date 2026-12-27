"""Independent payment reconstruction, including controls that fail the mapping."""

from pathlib import Path
from itertools import product
import json
import unittest

from rigidity_benchmark import assigned_advance as a


class AdvanceTest(unittest.TestCase):
    def test_six_menus_and_all_864_invoices(self):
        count = 0
        for mode, loss, paid in product(a.STATES, a.LOSSES, (0, 7)):
            table = a.menu(mode)
            for inspect in (False, True):
                for i, j in product(range(8), repeat=2):
                    if not inspect and i != j:
                        continue
                    residual = []
                    for ticket, end in enumerate((i, j)):
                        credit = 14 if end == paid else 14-loss
                        residual.append(table[ticket][end]-credit + (2 if inspect else 0))
                    self.assertEqual(a.charge(table, loss, paid, inspect, (i, j)),
                                     (14+residual[0], 14+residual[1]))
                    count += 1
        self.assertEqual(count, 864)
        with self.assertRaises(ValueError):
            a.charge(a.menu("equal"), 4, 0, False, (0, 1))

    def test_branch_optima_match_only_with_both_prices(self):
        for loss in (4, 10):
            pair = a.audit("equal", loss)
            for label, index in (("prepaid_old", 0), ("prepaid_other", 7)):
                s = pair[label]
                self.assertEqual(s["inspect"]["best"], 60+loss)
                self.assertEqual(s["waive"]["best"], 68)
                self.assertEqual(s["inspect"]["winners"], [[index, 1]])
                self.assertEqual(s["waive"]["winners"], [[index, index]])
            self.assertTrue(pair["equivalent"])
            self.assertEqual(pair["comparisons"]["inspect"]["different_tickets"], 0)
            self.assertEqual(pair["comparisons"]["waive"]["different_tickets"], 0)

    def test_negative_controls(self):
        old = a.audit("original", 10)
        self.assertFalse(old["equivalent"])
        self.assertEqual(old["prepaid_other"]["inspect"]["best"], 80)
        self.assertEqual(old["prepaid_other"]["waive"]["best"], 88)
        half = a.audit("one_ticket", 4)
        self.assertEqual(half["prepaid_other"]["inspect"]["best"], 64)
        self.assertEqual(half["prepaid_other"]["waive"]["best"], 76)
        self.assertFalse(half["equivalent"])
        self.assertGreater(old["comparisons"]["inspect"]["different_tickets"],
                           old["comparisons"]["inspect"]["different_total"])

    def test_published(self):
        base = Path(__file__).resolve().parents[1]/"research/benchmark-results/identification-controls"
        self.assertEqual(json.loads((base/"assigned-advance/exact.json").read_bytes()), a.summary())
