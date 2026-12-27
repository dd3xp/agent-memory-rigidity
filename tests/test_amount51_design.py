import copy
from itertools import combinations
import unittest

from rigidity_benchmark import amount51_design as d


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        self.plan = d.build("a"*64)

    def test_complete_panel(self):
        self.assertEqual((d.CAP, d.ATTEMPT_CAP), (105, 120))
        self.assertEqual(d.qualification(self.plan)["jobs"], 30)
        self.assertEqual(len(d.allowed_slots(self.plan)), 105)
        for g in self.plan["schedule"]:
            cells = g["sequence"]
            for i in range(0, 32, 4):
                group = cells[i:i+4]
                self.assertEqual(len({(x["width"], x["changed"]) for x in group}), 1)
                self.assertEqual([x["position"] for x in group], [0, 1, 0, 1])
                self.assertEqual([x["aid"] for x in group].count(True), 2)
            for price in (True, False):
                self.assertEqual(sum(x["aid"] for x in cells[::4] if x["changed"] == price), 2)

    def test_hint_enumeration(self):
        for g in self.plan["schedule"]:
            spec = d.job(g, g["sequence"][0])
            a = [r["amount"] for r in spec["streams"]]
            actual = {tuple(sorted(t)) for t in combinations(a, 3) if sum(t) == spec["target"]}
            variants = [d.hint(spec, k)["possibilities"] for k in (False, True)]
            self.assertEqual(variants[0], list(reversed(variants[1])))
            self.assertEqual(set(map(tuple, variants[0])), actual)
            minimal = dict(streams=[dict(amount=v) for v in reversed(a)], target=spec["target"])
            self.assertEqual(d.hint(spec, False), d.hint(minimal, False))

    def test_nonidentifying_amounts(self):
        for a, t in [([10]*17, 30), ([12]*16+[40], 36), ([1]*17, 4), ([False]*17, 3)]:
            with self.assertRaises(ValueError):
                d.amount_triples(a, t)

    def test_reject_drift_and_bad_lottery(self):
        changed = copy.deepcopy(self.plan)
        changed["schedule"][0]["sequence"][1]["aid"] = 1
        with self.assertRaises(ValueError):
            d.allowed_slots(changed)
        self.assertEqual(len(d.assign(self.plan, d.lottery())), 96)
        for invalid in ([], [False]*48, [0]*47, [2]*48):
            with self.assertRaises(ValueError):
                d.assign(self.plan, invalid)
