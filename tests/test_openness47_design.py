import unittest
from copy import deepcopy

from rigidity_benchmark import openness47_design as d


class OpennessGeometry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = d.build(dict(seed="1" * 64, coins="01" * 128))

    def test_nested_feasible_sets(self):
        summary = d.qualification(self.plan)
        self.assertEqual(summary["enumerated"], 40960)
        for g in self.plan["schedule"]:
            self.assertEqual(set(range(2)), {x["position"] for x in g["sequence"]})
            volume, names = set(), set()
            for x in g["sequence"]:
                spec = d.task(g, item=x)
                volume.add(sum(r["volume"] for r in spec["streams"]))
                names.add(tuple((r["stream"], r["amount"]) for r in spec["streams"]))
                self.assertEqual((spec["center"], spec["tolerance"]), (44, 1))
                self.assertTrue(all(10 <= r["volume"] < 100 for r in spec["streams"]))
            self.assertEqual((len(volume), len(names)), (1, 1))

    def test_anchor_and_price_swap(self):
        for g in self.plan["schedule"]:
            a, b = [d.display(bits, g["names"]) for bits in (d.A, d.B)]
            for k in d.WIDTHS:
                s, t = [d.feasible(d.task(g, item={"width": k, "changed": f})) for f in (False, True)]
                self.assertEqual((len(s), s[a], t[a]), (k, 22, 34))
                if k == 1:
                    self.assertNotIn(b, t)
                else:
                    self.assertEqual((s[b], t[b]), (34, 22))

    def test_tamper_rejected(self):
        p = deepcopy(self.plan)
        p["schedule"][0]["sequence"][0]["width"] = 4
        with self.assertRaises(ValueError):
            d.allowed_slots(p)
        with self.assertRaises(ValueError):
            d.build(dict(seed="a" * 64, coins="1" * 255))

    def test_order_coins_do_not_select_worlds(self):
        p = d.build(dict(seed="1" * 64, coins="10" * 128))
        self.assertEqual(len(d.allowed_slots(p)), 608)
        for g, h in zip(p["schedule"], self.plan["schedule"], strict=True):
            self.assertEqual(g["volumes"], h["volumes"])
            self.assertEqual(g["old"], h["old"])
            self.assertEqual(len({(t["width"], t["changed"]) for t in g["sequence"]}), 8)
            for x, y in zip(g["sequence"], h["sequence"], strict=True):
                self.assertNotEqual(x["arm"], y["arm"])
                self.assertEqual(d.task(g, item=x), d.task(h, item=y))
