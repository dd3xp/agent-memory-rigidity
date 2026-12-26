from copy import deepcopy
from itertools import product
import unittest

from rigidity_benchmark.price_reversal import check, charge, control, excluded


class PriceReversal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = control()

    def test_novelty(self):
        amounts = [tuple(sorted(r["amounts"])) for h in self.dataset["blocks"] for r in (*h["old"], h)]
        self.assertEqual(len(amounts), len(set(amounts)))
        self.assertEqual(len(amounts), 18)
        self.assertFalse(set(amounts) & excluded())

    def test_reversal_keeps_validity_and_gap(self):
        cells = self.dataset["checks"]
        self.assertEqual(len(cells), 192)
        self.assertEqual(len({(c["block"], c["ledger"], c["mirrored"], c["reversed_price"], c["width"])
                              for c in cells}), 192)
        for a, b in zip(cells[::2], cells[1::2], strict=True):
            self.assertEqual(a["costs"].keys(), b["costs"].keys())
            self.assertEqual(a["optimal"], a["prior"])
            self.assertEqual(a["excess_if_reused"], 0)
            self.assertEqual(b["excess_if_reused"], 12 if len(b["costs"]) > 1 else 0)
            self.assertTrue(all(a["costs"][p]+b["costs"][p] == 56 for p in a["costs"]))

    def test_row_costs_and_mirror(self):
        for g in self.dataset["blocks"]:
            v = g["offsets"]
            yes, no = [[4+sign*t for t in v] for sign in (1, -1)]
            self.assertEqual(sorted(yes), list(range(1, 8)))
            self.assertEqual(sorted(no), list(range(1, 8)))
            for bits in product("01", repeat=7):
                paid = sum((yes if digit == "1" else no)[i] for i, digit in enumerate(bits))
                other = ["10"[int(b)] for b in bits]
                self.assertEqual(charge(bits, v, False, False), paid)
                self.assertEqual(charge(other, v, False, True), paid)
                self.assertEqual(charge(bits, v, True, False), 56-paid)

    def test_fail_closed(self):
        for fault in ("amounts", "price", "volumes", "roster"):
            g = deepcopy(self.dataset["blocks"])
            if fault == "amounts":
                g[2]["amounts"] = g[1]["amounts"]
            elif fault == "price":
                g[3]["offsets"] = [-x for x in g[3]["offsets"]]
            elif fault == "volumes":
                g[1]["flat"] = g[1]["growing"]
            else:
                g.pop()
            with self.subTest(fault), self.assertRaises(ValueError):
                check(g)
