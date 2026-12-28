"""Matched synthetic examples. All cell counts and history-level bills stay fixed."""

from collections import Counter
from copy import deepcopy
from unittest import TestCase

from rigidity_benchmark import openness47_design as h
from rigidity_benchmark.awm64_design import replica
from rigidity_benchmark.price44_request import execute_plan
from rigidity_benchmark.rollup_cue_mirrors import CATEGORIES, STATES, category, mirrors
from rigidity_benchmark.rollup_cue_score import aggregate
from rigidity_benchmark.rollup_cues import CELLS
from rigidity_benchmark.rollup_relabel import presentation
from tests.test_rollup_cues import fixture


def expense_pairs(groups, exchanges):
    """Trade the changed-price errors of k out of six pairs of writers."""
    panels = {}
    for g in groups:
        owner = g["owner"]

        def strategy(price, name, row):
            if owner > 12 or name == price:
                return price
            follows_letter_in_conflict = owner <= 6
            if price and (owner-1) % 6 < exchanges:
                follows_letter_in_conflict = not follows_letter_in_conflict
            return name if (name != row) == follows_letter_in_conflict else price

        cheap = fixture(g, lambda price, n, r: price)
        panels[owner] = dict(facts=cheap, procedure=fixture(g, strategy), awm_rule=cheap)
    return panels


class MirrorTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups = replica()["schedule"]

    def test_two_prices_for_each_category(self):
        for price in (False, True):
            cells = [c for c in CELLS if c[0] == price]
            self.assertCountEqual([category(c) for c in cells], CATEGORIES)
            for c in cells:
                if category(c) == "letter_costly":
                    self.assertTrue(c[0] == c[2] != c[1])
                if category(c) == "row_costly":
                    self.assertTrue(c[0] == c[1] != c[2])

    def test_equal_cells_and_same_individual_costs_different_history_support(self):
        reference = None
        for k in range(7):
            panels = expense_pairs(self.groups, k)
            outcomes = aggregate(self.groups, panels)
            contrast = outcomes["differences"]["procedure_vs_facts"]
            table = mirrors(self.groups, panels)["comparisons"]
            counts = {c: sum(p["procedure"][c]["cost"] == 34 for p in panels.values()) for c in CELLS}
            losses = {(i, price): sum(p["procedure"][c]["cost"] - p["facts"][c]["cost"]
                                      for c in CELLS if c[0] == price)
                      for i, p in panels.items() for price in (False, True)}
            same = (counts, losses, outcomes["arms"], outcomes["exact_patterns"], contrast["terms"])
            if reference is None:
                reference = same
            self.assertEqual(reference, same)
            self.assertEqual(Counter(counts.values()), {0: 4, 6: 4})
            self.assertEqual(Counter(losses.values()), {0: 40, 12: 24})
            self.assertEqual(outcomes["exact_patterns"]["procedure"], {"mixed": 12, "cheap": 20})
            self.assertEqual(contrast["bill_difference"], 288)
            self.assertEqual(contrast["tests"]["name"]["positive"], 12)
            test = contrast["tests"]["name_minus_position"]
            self.assertEqual((test["positive"], test["negative"]), (6+k, 0))
            self.assertEqual(test["four_test_adjusted"], 8/2**(6+k))
            self.assertEqual(outcomes["name_screen_passed"], k >= 2)
            for ref in ("facts", "awm_rule"):
                rows = table["procedure_vs_"+ref]
                m = rows["letter_costly"]
                self.assertEqual(m["all_four_delivered"], 32)
                self.assertEqual(m["higher_both"], 6-k)
                self.assertEqual(m["original_by_repriced"][0][2], k)
                self.assertEqual(m["original_by_repriced"][2][0], k)
                self.assertEqual(rows["both_costly"]["higher_both"], 6-k)

    def test_missing_nondelivery_and_reverse_switches_have_separate_entries(self):
        panels = expense_pairs(self.groups, 0)
        cell = (False, 1, 0)
        panels[1]["procedure"][cell] = None
        g = self.groups[1]
        job = presentation(g, h.task(g, item=dict(width=2, changed=False)), 1, 0)
        panels[g["owner"]]["procedure"][cell] = execute_plan(job, None, "blocked")
        panels[3]["facts"], panels[3]["procedure"] = deepcopy(panels[3]["procedure"]), panels[3]["facts"]
        report = mirrors(self.groups, panels)
        block = report["comparisons"]["procedure_vs_facts"]["letter_costly"]
        counts = block["original_by_repriced"]
        self.assertEqual(report["states"], list(STATES))
        for v in ("unknown", "nondelivery"):
            self.assertEqual(counts[STATES.index(v)][STATES.index("higher")], 1)
        self.assertEqual((block["higher_both"], block["lower_both"], block["all_four_delivered"]), (3, 1, 30))
        self.assertEqual(sum(map(sum, counts)), 32)
