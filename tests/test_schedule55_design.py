import copy
from collections import Counter
import unittest

from rigidity_benchmark import schedule55_design as d
from rigidity_benchmark.schedule_offers import Market, paid


class MenuTests(unittest.TestCase):
    def setUp(self):
        self.plan = d.build("d6"*32)

    def test_disjoint_open_training(self):
        x = d.qualification(self.plan)
        self.assertEqual((x["numeric_jobs"], x["old_jobs"], x["possible_calls"]), (42, 6, 168))
        self.assertNotIn(d.TRAIN[-1][:2], d.OPEN)
        self.assertEqual(d.CAP, 12+84+72)

    def test_potential_slots_only_once(self):
        a = d.allowed_slots(self.plan)
        self.assertEqual(Counter((s["phase"], s["stage"]) for s in a.values()),
                         {("acquisition", "slot"): 6, ("acquisition", "write"): 3,
                          ("acquisition", "follow"): 3, ("evaluation", "slot"): 84,
                          ("evaluation", "follow"): 72})
        allocation = d.assign(self.plan, [0, 1]*21)
        for g in self.plan["schedule"]:
            for x, y in zip(g["sequence"][::2], g["sequence"][1::2], strict=True):
                self.assertEqual({allocation[r["slot"]] for r in (x, y)}, set(d.ARMS))
        with self.assertRaises(ValueError):
            d.assign(self.plan, [True]*42)

    def test_cross(self):
        for n in (40, 160, 320):
            for k in (2, 8):
                for c in (False, True):
                    env = Market(n, k, c)
                    totals = [paid(env.book(i, looked_up=True)) for i in range(1, n+1)]
                    self.assertEqual(sum(t < env.old for t in totals), k if c else 0)
                    self.assertEqual(min(totals), 16)
                    self.assertEqual(sum(totals), n*23)
                    self.assertEqual(sum((t-23)**2 for t in totals), n*12)
                    self.assertEqual(len(set(totals)), 7)
                    self.assertNotIn("alternatives_by_rate", d.material(env, "ABCDEF"))
                    self.assertEqual(len(d.material(env, "ABCDEF", True)["alternatives_by_rate"]), 7)

    def test_invalid_schedule(self):
        for key, value in (("low_count", 4), ("position", True), ("scene", -1), ("slot", "x")):
            plan = copy.deepcopy(self.plan)
            plan["schedule"][0]["sequence"][0][key] = value
            with self.assertRaises(ValueError):
                d.allowed_slots(plan)
        with self.assertRaises(ValueError):
            d.material(Market(0, 0, False), "ABCDEF", True)
