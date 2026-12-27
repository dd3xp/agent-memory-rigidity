"""Verify the actual displayed orders and both directions of the held-out graph control."""

from copy import deepcopy
from itertools import product
from unittest import TestCase

from rigidity_benchmark import breadth54_design as d


def feasible(task):
    choices = product(*(task["options"][name] for name in "ABC"))
    return {tuple(x[0] for x in triple): sum(x[2] for x in triple) for triple in choices
            if abs(sum(x[1] for x in triple)) <= task["max_abs_error"]}


class BreadthDesignTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = d.build("54"*32)

    def test_numeric_exposure_schedule(self):
        self.assertEqual(d.qualification(self.plan)["numeric_jobs"], 66)
        slots = d.allowed_slots(self.plan)
        self.assertEqual(len(slots), 129)
        for g in self.plan["schedule"]:
            for a, b in zip(g["sequence"][::2], g["sequence"][1::2], strict=True):
                self.assertEqual(d.job(g, a), d.job(g, b))
                self.assertEqual(a["split"], slots[a["slot"]]["split"])
                self.assertNotIn("many", slots[a["slot"]])
                for side in (0, 1):
                    mapping = d.assign(self.plan, [side]*60)
                    self.assertEqual({mapping[a["slot"]], mapping[b["slot"]]}, {"facts", "procedure"})

    def test_repriced_numbers_and_fixed_gain(self):
        for g in self.plan["schedule"]:
            labels = d.base.encode(g, d.base.OLD)
            old = tuple(labels[k] for k in "ABC")
            for changed in (False, True):
                previous = set()
                cheapest = set()
                for idx, w in enumerate(d.WIDTHS):
                    a, b = [feasible(d.job(g, dict(width=w, changed=changed, split=s))) for s in (False, True)]
                    self.assertEqual(set(a), set(b))
                    self.assertEqual(len(a), w)
                    self.assertLess(previous, set(a))
                    previous = set(a)
                    self.assertEqual(sum(a.values()), sum(b.values()))
                    if w <= 10:
                        self.assertEqual(a, b)
                    for col, better in ((a, [0, 1, 1, 1, 1]), (b, [0, 1, 26, 51, 76])):
                        self.assertEqual(col[old], 18 if changed else 12)
                        self.assertEqual(sum(v < col[old] for v in col.values()), better[idx] if changed else 0)
                        self.assertEqual(sum(v == min(col.values()) for v in col.values()), 1)
                        if w > 1 and changed:
                            self.assertEqual(min(col.values()), 14)
                            cheapest.add(min(col, key=col.get))
                            self.assertEqual(min(v for k, v in col.items() if k != old
                                                 and sum(i != j for i, j in zip(k, old)) == 1), 19)
                self.assertEqual(len(cheapest), int(changed))

    def test_stable_prices_and_practice(self):
        for g in self.plan["schedule"]:
            for spec in g["old"]:
                self.assertEqual(list(feasible(spec).values()), [12])
            for split in (False, True):
                a, b = [d.job(g, dict(width=160, changed=c, split=split)) for c in (False, True)]
                for k, values in a["options"].items():
                    changes = [(left[2], right[2]) for left, right in zip(values, b["options"][k])
                               if left != right]
                    self.assertEqual(changes, [(4, 6)])

    def test_reject_other_designs(self):
        with self.assertRaises(ValueError):
            d.allowed_slots(d.base.build(self.plan["seed"]))
        p = deepcopy(self.plan)
        p["neighbor_price"] = 5
        with self.assertRaises(ValueError):
            d.allowed_slots(p)
        with self.assertRaises(ValueError):
            d.assign(self.plan, [1]*59)
