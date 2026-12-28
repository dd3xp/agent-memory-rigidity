"""Structural checks for a possible future manipulation. All subjects are simulated."""

from copy import deepcopy
from unittest import TestCase

from rigidity_benchmark.awm64_design import build
from rigidity_benchmark.rollup43_design import NAMES
from rigidity_benchmark.rollup_key_ambiguity import synthetic_choice
from rigidity_benchmark.rollup_key_rotation import Shift, candidates, probe, preview
from rigidity_benchmark.rollup_output_keys import (A, CELLS, IDENTITY, _relative, _shape,
                                                  evaluate, layouts)


class RotationTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups = build("3"*64)["main35"]

    def test_geometry_only_filter(self):
        self.assertEqual(len(layouts()), 108)
        self.assertEqual(len(candidates()), 72)
        self.assertEqual(len({p.base for p in candidates()}), 72)
        for p in candidates():
            self.assertEqual(_shape(p.rename), (1, 1, 1, 1, 3))
            rotated = tuple(p.rename[i] for i in p.base.alternate_names)
            self.assertEqual(_shape(_relative(p.rename, rotated)), (1, 2, 4))

    def test_no_change_to_prices_rows_or_tool_optimum(self):
        groups = deepcopy(self.groups)
        for i, p in enumerate(candidates()):
            g = self.groups[i % len(self.groups)]
            for c in CELLS:
                left, right = probe(g, p, c)
                self.assertEqual(synthetic_choice(left, repair_only=False),
                                 synthetic_choice(right, repair_only=False))
                changed = 0
                for before, after in zip(left["streams"], right["streams"], strict=True):
                    changed += before["stream"] != after["stream"]
                    self.assertNotEqual(after["stream"], after["publish_key"])
                    after["stream"] = before["stream"]
                self.assertEqual(changed, 3)
                self.assertEqual(left, right)
        self.assertEqual(self.groups, groups)

    def test_different_predictions_even_with_equal_bills(self):
        for i, p in enumerate(candidates()):
            self.assertEqual(preview(self.groups[i % len(self.groups)], p), {
                "base": {"old_old_expensive": 4, "repair_old_expensive": 2},
                "renamed": {"old_old_expensive": 4, "repair_other_expensive": 2}})

    def test_opposite_changes_on_paired_jobs(self):
        for g in self.groups:
            p = candidates()[g["owner"]-1]
            old = "".join("1" if g["names"].index(n) in A else "0" for n in NAMES)
            for price, name, key in CELLS:
                raw = []
                for j in probe(g, p, (price, name, key)):
                    self.assertEqual(evaluate(j, old)["cost"], 22 if price == key else 34)
                    raw.append(evaluate(j, synthetic_choice(j, repair_only=True))["cost"])
                self.assertEqual(raw, [34 if price == name and price != key else 22,
                                       34 if price != name and price == key else 22])

    def test_ineligible_design_rejected(self):
        with self.assertRaises(ValueError):
            probe(self.groups[0], Shift(layouts()[0], IDENTITY), CELLS[0])
