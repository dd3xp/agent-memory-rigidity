"""Synthetic repeat assignments. No archived replies or network requests."""

from copy import deepcopy
from itertools import product
from unittest import TestCase

from rigidity_benchmark import openness47_design as h
from rigidity_benchmark.awm64_design import build
from rigidity_benchmark.price44_request import execute_plan
from rigidity_benchmark.rollup_cue_design import ARMS, allocate, assignment
from rigidity_benchmark.rollup_cue_retest import CONFLICT, _direction, retest
from rigidity_benchmark.rollup_cue_score import aggregate
from rigidity_benchmark.rollup_cues import CELLS, terms
from rigidity_benchmark.rollup_relabel import presentation
from tests.test_rollup_cues import fixture


SEED = "c"*64
TARGET = "procedure_vs_facts"


def previous(groups):
    rows = []
    for group in groups:
        owner = group["owner"]
        for item in group["sequence"]:
            keep = item["arm"] == "procedure" and owner <= 5
            change = item["width"] > 1 and item["changed"] and not keep
            plan = h.display(h.B if change else h.A, group["names"])
            result = execute_plan(h.task(group, item=item), plan, "submitted")
            rows.append(dict(owner=owner, slot=item["slot"], result=result))
    return rows


def current(groups, follow_names, follow_rows):
    panels = {}
    for g in groups:
        i = g["owner"]
        correct = fixture(g, lambda price, n, r: price)
        strategy = fixture(g, lambda price, n, r: n if i in follow_names else r if i in follow_rows else price)
        panels[i] = dict(facts=correct, procedure=strategy, awm_rule=correct)
    rows = [dict(owner=i, arm=arm, cell=list(cell), slot=slot, result=panels[i][arm][cell])
            for slot, i, cell, arm in assignment(allocate(SEED))]
    return rows, panels


def select(rows, i, cell, arm="procedure"):
    return next(row for row in rows if row["owner"] == i and row["arm"] == arm and row["cell"] == cell)


class RetestTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups = build("b"*64)["main35"]
        cls.earlier = previous(cls.groups)
        cls.later, _ = current(cls.groups, {1, 2}, {6, 7, 8})

    def report(self, rows, earlier=None):
        return retest(self.groups, SEED, self.earlier if earlier is None else earlier, rows)

    def test_constant_published_marginals_allow_any_overlap_from_zero_to_five(self):
        reference = None
        for shared in range(6):
            affected = [*range(1, shared+1), *range(6, 11-shared)]
            rows, panels = current(self.groups, affected[:2], affected[2:])
            summary = aggregate(self.groups, panels)
            if reference is None:
                reference = summary
            self.assertEqual(summary, reference)
            report = self.report(rows)
            self.assertEqual((report["histories"], report["repeated_inputs"]), (32, 192))
            self.assertEqual(len(report["choices"]), len(ARMS))
            strict = report["contrasts"][TARGET]["strict"]
            self.assertEqual((strict["earlier"], strict["later"], strict["repeated"]), (5, 5, shared))
            self.assertEqual(strict["possible_overlap"], [0, 5])
            self.assertEqual((strict["earlier_only"], strict["later_only"]), (5-shared, 5-shared))
            self.assertEqual(report["choices"]["procedure"]["repriced"]["repeated"], shared)

    def test_matching_recurrence_and_scores_still_allow_opposite_conflict_directions(self):
        first, panel1 = current(self.groups, {1, 2}, {6, 7, 8})
        second, panel2 = current(self.groups, {6, 7}, {1, 2, 8})
        self.assertEqual(aggregate(self.groups, panel1), aggregate(self.groups, panel2))
        x, y = self.report(first), self.report(second)
        self.assertEqual(x["choices"], y["choices"])
        a, b = x["contrasts"][TARGET], y["contrasts"][TARGET]
        self.assertEqual(a["strict"], b["strict"])
        self.assertEqual(a["strict"]["repeated"], 2)
        self.assertEqual(a["repeat_by_conflict"][0], [2, 0, 0, 0])
        self.assertEqual(b["repeat_by_conflict"][0], [0, 2, 0, 0])
        self.assertEqual(sum(map(sum, b["repeat_by_conflict"])), 32)

    def test_expensive_in_both_arms_is_not_a_paired_loss(self):
        rows = deepcopy(self.later)
        select(rows, 1, [True, 0, 0], "facts")["result"] = select(rows, 1, [True, 0, 0])["result"]
        report = self.report(rows)
        self.assertEqual(report["choices"]["procedure"]["repriced"]["repeated"], 2)
        strict = report["contrasts"][TARGET]["strict"]
        self.assertEqual((strict["repeated"], strict["later"]), (1, 4))
        self.assertEqual(strict["table"][0][3], 1)

    def test_benefit_direction_and_price_specific_expensive_role(self):
        rows = deepcopy(self.later)
        for price in (True, False):
            job = h.task(self.groups[0], item=dict(width=2, changed=price))
            dear = execute_plan(job, h.display(h.A if price else h.B, self.groups[0]["names"]), "submitted")
            select(rows, 1, [price, 0, 0], "facts")["result"] = dear
        report = self.report(rows)
        original = report["choices"]["facts"]["original"]
        self.assertEqual((original["event"], original["later"]), ("alternative", 1))
        self.assertEqual(report["contrasts"][TARGET]["strict"]["table"][0][-1], 1)
        select(rows, 1, [False, 0, 0], "facts")["result"] = select(rows, 1, [False, 0, 0])["result"]
        select(rows, 1, [True, 0, 0])["result"] = select(rows, 1, [True, 0, 0], "awm_rule")["result"]
        self.assertEqual(self.report(rows)["contrasts"][TARGET]["strict"]["table"][0][1], 1)

    def test_nondelivery_on_a_control_or_a_conflict_has_different_denominators(self):
        rows = deepcopy(self.later)
        for owner, n, r in ((1, 0, 0), (2, 1, 0)):
            g = self.groups[owner-1]
            job = presentation(g, h.task(g, item=dict(width=2, changed=True)), n, r)
            select(rows, owner, [True, n, r])["result"] = execute_plan(job, None, "invalid")
        report = self.report(rows)
        target = report["contrasts"][TARGET]
        self.assertEqual(target["strict"]["table"][0][4], 1)
        self.assertEqual(target["repeat_by_conflict"][-1], [1, 0, 0, 0])
        self.assertEqual(target["repeat_by_conflict"][0], [0, 0, 0, 1])

    def test_reject_missing_duplicate_or_mismatched_schedules(self):
        for rows in (self.later[:-1], [self.later[2], *self.later[1:]],
                     [dict(self.later[0], owner=0), *self.later[1:]]):
            with self.assertRaises(ValueError):
                self.report(rows)
        with self.assertRaises(ValueError):
            self.report(self.later, self.earlier[1:])
        with self.assertRaises(ValueError):
            retest(self.groups, "d"*64, self.earlier, self.later)

    def test_reject_unobserved_or_altered_charges_even_outside_original_controls(self):
        for field in (None, 999):
            rows = deepcopy(self.later)
            row = select(rows, 3, [True, 1, 1])
            row["result"] = None if field is None else dict(row["result"], cost=field)
            with self.assertRaises(ValueError):
                self.report(rows)

    def test_cost_direction_is_the_registered_contrast_on_every_delivered_conflict(self):
        magnitudes = set()
        for signs in product((1, -1), repeat=8):
            data, delta = {}, dict.fromkeys(CELLS, 0)
            difference = 0
            for i, c in enumerate(CONFLICT):
                x, y = signs[2*i:2*i+2]
                delta[c] = x-y
                for arm, role in (("procedure", x), ("facts", y)):
                    data[1, arm, c] = role, 28-6*role*(-1)**c[0]
                gap = data[1, "procedure", c][1] - data[1, "facts", c][1]
                difference += gap if c[0] != c[1] else -gap
            values = terms(delta)
            self.assertEqual(difference, 3*(values["name"]-values["position"]))
            expected = "letter" if difference > 0 else "row" if difference < 0 else "tie"
            self.assertEqual(_direction(data, 1, "procedure", "facts"), expected)
            magnitudes.add(difference)
        self.assertEqual(magnitudes, set(range(-48, 49, 12)))

    def test_different_file_orders_do_not_change_the_pairing(self):
        self.assertEqual(self.report(self.later), self.report(self.later[::-1], self.earlier[::-1]))
