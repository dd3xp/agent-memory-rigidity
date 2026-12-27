from copy import deepcopy
from itertools import product
from unittest import TestCase

from rigidity_benchmark import rank53_design as d


class DesignTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = d.build("a8"*32)

    def test_complete_schedule(self):
        q = d.qualification(self.plan)
        self.assertEqual(q["heldout_pairs"], 60)
        self.assertEqual(q["numeric_jobs"], 66)
        self.assertEqual(len(d.allowed_slots(self.plan)), 129)
        for flip in (0, 1):
            assignment = d.assign(self.plan, [flip]*60)
            for g in self.plan["schedule"]:
                for x, y in zip(g["sequence"][::2], g["sequence"][1::2], strict=True):
                    self.assertEqual({assignment[i["slot"]] for i in (x, y)}, {"procedure", "facts"})
                    self.assertEqual(d.job(g, x), d.job(g, y))
                    self.assertNotIn("many", x)

    def test_public_display_costs_and_unique_optima(self):
        for g in self.plan["schedule"]:
            for c in (False, True):
                previous = set()
                for w in d.WIDTHS:
                    a, b = [d.job(g, dict(changed=c, interior=r, width=w)) for r in (False, True)]
                    def accepted(spec):
                        choices = product(*(spec["options"][k] for k in "ABC"))
                        return {tuple(t[0] for t in x): sum(t[2] for t in x) for x in choices
                                if abs(sum(t[1] for t in x)) <= spec["max_abs_error"]}
                    valid = accepted(a)
                    self.assertEqual(valid, accepted(b))
                    self.assertEqual(len(valid), w)
                    self.assertLess(previous, valid.keys())
                    previous = set(valid)
                    self.assertEqual(sum(v == min(valid.values()) for v in valid.values()), 1)
                    for k in "ABC":
                        self.assertEqual([x[:2] for x in a["options"][k]], [x[:2] for x in b["options"][k]])

    def test_old_ranks_and_infeasible_cheapest_choices(self):
        for g in self.plan["schedule"]:
            old = d.base.encode(g, (0, 0, 0))
            cheapest = []
            for interior in (False, True):
                spec = d.job(g, dict(changed=True, interior=interior, width=160))
                groups = spec["options"]
                ranks = []
                for k, group in groups.items():
                    self.assertEqual(next(p for label, _, p in group if label == old[k]), 8)
                    ranks.append(sum(p > 8 for _, _, p in group))
                self.assertEqual(sorted(ranks), [1, 4, 5] if interior else [0]*3)
                triples = product(*[[x for x in groups[k] if x[2] == min(t[2] for t in groups[k])] for k in "ABC"])
                keys = set()
                for triple in triples:
                    self.assertGreater(abs(sum(x[1] for x in triple)), spec["max_abs_error"])
                    keys.add(tuple(x[0] for x in triple))
                self.assertEqual(len(keys), 20)
                cheapest.append(keys)
            self.assertEqual(*cheapest)

    def test_plan_rejects_mislabelling_or_old_release(self):
        with self.assertRaises(ValueError):
            d.allowed_slots(d.base.build(self.plan["seed"]))
        changed = deepcopy(self.plan)
        changed["schedule"][0]["sequence"][1]["interior"] = 1
        with self.assertRaises(ValueError):
            d.allowed_slots(changed)
        with self.assertRaises(ValueError):
            d.assign(self.plan, [True]*60)
