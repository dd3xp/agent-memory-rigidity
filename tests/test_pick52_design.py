from collections import Counter
from copy import deepcopy
from itertools import product
from unittest import TestCase

from rigidity_benchmark import pick52_design as d


def options(spec):
    values = {}
    for triple in product(*(spec["options"][k] for k in d.GROUPS)):
        if abs(sum(x[1] for x in triple)) <= spec["max_abs_error"]:
            values[tuple(x[0] for x in triple)] = sum(x[2] for x in triple)
    return values


class ThreePickDesignTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = d.build("e"*64)

    def test_generated_variants(self):
        for seed in "0b7f":
            result = d.qualification(d.build(seed*64))
            self.assertEqual(result["jobs"], 66)
            self.assertEqual(result["model_calls"], 0)

    def test_full_schedule(self):
        self.assertEqual(len(d.allowed_slots(self.plan)), 129)
        for choice in (0, 1):
            arms = d.assign(self.plan, [choice]*60)
            for g in self.plan["schedule"]:
                seq = g["sequence"]
                self.assertEqual(len(seq), 40)
                for x, y in zip(seq[::2], seq[1::2]):
                    self.assertEqual(x["scene"], y["scene"])
                    self.assertEqual(d.job(g, x), d.job(g, y))
                    self.assertEqual({arms[v["slot"]] for v in (x, y)}, {"facts", "procedure"})
        with self.assertRaises(ValueError):
            d.assign(self.plan, [False]*60)

    def test_displayed_old_and_held_out(self):
        for g in self.plan["schedule"]:
            first = d.encode(g, d.OLD)
            old = tuple(first[k] for k in d.GROUPS)
            self.assertNotEqual(g["old"][0], g["old"][1])
            for spec in g["old"]:
                self.assertEqual(options(spec), {old: 12})
            for x in g["sequence"][::2]:
                spec = d.job(g, x)
                self.assertEqual(set(spec), {"max_abs_error", "options"})
                self.assertEqual(set(spec["options"]), set(d.GROUPS))
                for rows in spec["options"].values():
                    self.assertEqual(sorted(i for i, _, _ in rows), list(d.LABELS))
                visible = options(spec)
                self.assertEqual(len(visible), x["width"])
                self.assertEqual(visible[old], 24 if x["changed"] else 12)
                self.assertEqual(visible[old]-min(visible.values()), 12*int(x["changed"] and x["width"] > 1))
                expected = 1
                if x["many"] and x["changed"] and x["width"] > 1:
                    expected += (x["width"]-10)//2
                self.assertEqual(list(visible.values()).count(min(visible.values())), expected)

    def test_simple_selection_rules(self):
        for g in self.plan["schedule"]:
            for x in g["sequence"][::2]:
                if not x["changed"]:
                    continue
                spec = d.job(g, x)
                cheap = [[v for v in rows if v[2] == 4] for rows in spec["options"].values()]
                self.assertEqual([len(v) for v in cheap], [5, 5, 5])
                accepted = sum(abs(sum(v[1] for v in t)) <= spec["max_abs_error"] for t in product(*cheap))
                self.assertEqual(accepted, {1: 0, 10: 1, 60: 26, 110: 51, 160: 76}[x["width"]]
                                 if x["many"] else int(x["width"] > 1))
                if x["width"] > 1:
                    near = tuple(min((r for r in spec["options"][k] if r[2] < 8),
                                     key=lambda r: abs(r[1]-next(v for _, v, p in spec["options"][k] if p == 8)))[0]
                                 for k in d.GROUPS)
                    self.assertEqual(options(spec)[near], 18)

    def test_counterbalance_and_frozen_assignment(self):
        self.assertEqual({g["low"] for g in self.plan["schedule"]}, {False, True})
        for path in ("groups", "shifts", "order", "sequence"):
            wrong = deepcopy(self.plan)
            wrong["schedule"][0][path].reverse()
            with self.assertRaises(ValueError):
                d.allowed_slots(wrong)
        self.assertEqual(Counter(d.assign(self.plan, d.lottery()).values()), {"facts": 60, "procedure": 60})
