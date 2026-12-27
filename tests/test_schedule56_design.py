import copy
from collections import Counter
from unittest import TestCase

from rigidity_benchmark import schedule56_design as d


class TariffDesign(TestCase):
    def setUp(self):
        self.plan = d.build("a1"*32)

    def test_disjoint_starts(self):
        q = d.qualification(self.plan)
        self.assertEqual((q["heldout_pairs"], q["old_jobs"], q["possible_calls"]), (51, 6, 168))
        self.assertEqual((q["voluntary_pairs"], q["assigned_pairs"]), (27, 24))
        self.assertTrue(set(d.TRAIN).isdisjoint(d.CELLS))
        a = d.allowed_slots(self.plan)
        self.assertEqual(Counter((s["phase"], s["stage"]) for s in a.values()),
                         {("acquisition", "slot"): 6, ("acquisition", "write"): 3,
                          ("acquisition", "follow"): 3, ("evaluation", "slot"): 102,
                          ("evaluation", "follow"): 54})

    def test_arms_and_price_tickets(self):
        arms = d.assign(self.plan, [0]*51)
        for g in self.plan["schedule"]:
            for x, y in zip(g["sequence"][::2], g["sequence"][1::2], strict=True):
                self.assertEqual(d.market(x), d.market(y))
                self.assertEqual({arms[r["slot"]] for r in (x, y)}, set(d.ARMS))
        with self.assertRaises(ValueError):
            d.assign(self.plan, [True]*51)

    def test_opening_hides_draw_and_only_counts_vary(self):
        for p in (1, 3):
            views = []
            for n, k in d.OPEN:
                cell = ("optional", n, k, True, p)
                a, b = [d.material((*cell, z), "ABCDEF") for z in (True, False)]
                self.assertEqual(a, b)
                self.assertNotIn("alternatives_by_rate", a)
                self.assertEqual((a.pop("alternatives"), a.pop("sale_low_count")), (n, k))
                views.append(a)
            self.assertTrue(all(v == views[0] for v in views))

    def test_matched_counters(self):
        for start, n, k, c, p in (*d.LATE, *d.CONTROLS[1:]):
            sale = start == "sale"
            ext = d.material((start, n, k, c, p, sale), "ABCDEF")
            vol = d.material(("optional", n, k, True, 3, sale), "ABCDEF", True)
            self.assertEqual(ext["alternatives_by_rate"], vol["alternatives_by_rate"])
            self.assertEqual(ext["opened_by"], "service")
            self.assertNotIn("sale_probability", ext)
            self.assertNotIn("lookup", ext["actions"])
            with self.assertRaises(ValueError):
                d.material((start, n, k, c, p, not sale), "ABCDEF")

    def test_reject_edited_schedule(self):
        for key, value in (("low_count", 4), ("position", True), ("scene", -1), ("slot", "x")):
            plan = copy.deepcopy(self.plan)
            plan["schedule"][0]["sequence"][0][key] = value
            with self.assertRaises(ValueError):
                d.allowed_slots(plan)
