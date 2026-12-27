"""Recompute physical positions using per-box booleans and check the exchange design."""

from collections import Counter, defaultdict
from copy import deepcopy
import unittest

from rigidity_benchmark import relay59_design as d


def after(initial, buttons):
    return "".join(x for x in d.BINS if (x in initial) != (x in buttons))


class Substitution(unittest.TestCase):
    def setUp(self):
        self.plan = d.build("e"*64)

    def test_counts(self):
        for seed in ("a", "9", "0", "f"):
            q = d.qualification(d.build(seed*64))
            self.assertEqual((q["possible_calls"], q["heldout_pairs"], q["distinct_jobs"]), (102, 36, 12))

    def test_unchanged_job_and_alternatives(self):
        jobs = defaultdict(list)
        for g in self.plan["schedule"]:
            self.assertEqual(len(set("".join(g["fixes"]))), 6)
            for p in g["practice"]:
                self.assertEqual(len(p["routes"]), 1)
                self.assertEqual(after(after(p["initial"], g["old"]), p["target"]), g["fixes"][g["role"]])
            for r in g["sequence"][::2]:
                fixes = {}
                for i, m in r["routes"].items():
                    current = after(r["initial"], m)
                    self.assertEqual(len(current), 6)
                    need = after(current, r["target"])
                    fixes[i] = need
                    self.assertEqual(after(current, need), r["target"])
                    self.assertEqual(len(set(need) & set(current))*2, len(need))
                self.assertEqual(len(set(fixes.values())), 47)
                self.assertEqual(Counter(map(len, fixes.values())), {2: 8, 4: 20, 6: 19})
                self.assertEqual(fixes[r["rival"]], g["fixes"][r["visible"]])
                self.assertEqual(fixes[r["selected"]], g["fixes"][r["goal"]])
                self.assertNotIn(g["fixes"][3-r["visible"]-r["goal"]], fixes.values())
                jobs[g["block"], r["goal"], r["visible"]].append(d.material(r, r["selected"]))
        self.assertEqual(len(jobs), 12)
        for (b, t, j), copies in jobs.items():
            self.assertEqual(copies, [copies[0]]*3)
            x = deepcopy(copies[0])
            y = deepcopy(jobs[b, t, 3-t-j][0])
            different = [(a, v) for a, v in zip(x.pop("transfers"), y.pop("transfers"), strict=True) if a != v]
            self.assertEqual(x, y)
            self.assertEqual(len(different), 1)
            self.assertEqual(different[0][0][0], different[0][1][0])
            self.assertNotEqual(different[0][0][0], x["selected"])

    def test_exposure_and_slots(self):
        slots = d.allowed_slots(self.plan)
        self.assertEqual(Counter(s["phase"] for s in slots.values()), {"acquisition": 30, "evaluation": 72})
        one = d.assign(self.plan, [0]*36)
        two = d.assign(self.plan, [1]*36)
        self.assertEqual(Counter(one.values()), {"procedure": 36, "facts": 36})
        self.assertTrue(all(one[i] != two[i] for i in one))
        with self.assertRaises(ValueError):
            d.assign(self.plan, [True]*36)

    def test_menu_mutation_invalidates_assignment(self):
        self.plan["schedule"][0]["sequence"][0]["target"] = "ABCDEF"
        self.plan["schedule"][0]["sequence"][0]["assigned"] = False
        with self.assertRaises(ValueError):
            d.allowed_slots(self.plan)
