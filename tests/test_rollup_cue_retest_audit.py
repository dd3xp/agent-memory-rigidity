"""Synthetic histories only. No model access, experiment folders or real replies."""

from copy import deepcopy
from itertools import product
from unittest import TestCase

from rigidity_benchmark import openness47_design as design
from rigidity_benchmark.awm64_design import build
from rigidity_benchmark.price44_request import execute_plan
from rigidity_benchmark.rollup_cue_design import ARMS, allocate, assignment
from rigidity_benchmark.rollup_cue_retest import retest
from rigidity_benchmark.rollup_cue_retest_audit import audit_retest
from tests.test_rollup_cue_public import ABSENT, release
from tests.test_rollup_cues import fixture


SEED = "4"*64
KEY = "procedure_vs_facts"
ORIGINAL, REPRICED = (False, 0, 0), (True, 0, 0)
# The first 15 histories form three blocks. The last 17 always adjust.
PRIOR = ("harm", "both_adjust", "both_repeat")
RECOVER = ("both_adjust", "both_repeat", "harm")
CATCH_UP = ("both_repeat", "harm", "both_adjust")


def retained(owner, arm, pattern):
    state = pattern[(owner-1)//5] if owner <= 15 else "both_adjust"
    return state == "both_repeat" or (arm == "procedure" and state == "harm")


def baseline():
    cells = {}
    for k, changed in (("2-stable", False), ("2-changed", True)):
        data = {a: dict(delivered=32, absent=0, old=32 if not changed else 10 if a == "procedure" else 5)
                for a in ARMS}
        cells[k] = dict(n=32, totals=data)
    facts = dict(harm=0, benefit=0, both_adjust=27, both_repeat=5, miss=0, outside=0, other=0)
    compared = dict(awm_rule=facts, procedure=dict(facts, harm=5, both_adjust=22))
    return dict(complete=True, support=dict(observed=1024, unknown=0, unopened=0), scientific=dict(assigned=dict(cells=cells)),
                price_response=dict(assigned={"2": dict(compared=compared)}))


def earlier(groups):
    rows = []
    for g in groups:
        i = g["owner"]
        for job in g["sequence"]:
            switch = job["changed"] and job["width"] > 1 and not retained(i, job["arm"], PRIOR)
            plan = design.display(design.B if switch else design.A, g["names"])
            result = execute_plan(design.task(g, item=job), plan, "submitted")
            rows.append(dict(owner=i, slot=job["slot"], result=result))
    return rows


def sample(groups, old, pattern, changes=None):
    panels = {}
    for g in groups:
        i = g["owner"]
        panels[i] = {}
        for arm in ARMS:
            keep = retained(i, arm, pattern)
            panels[i][arm] = fixture(g, lambda p, n, r, k=keep: p and (n or r or not k))
    for (owner, arm, cell), result in (changes or {}).items():
        panels[owner][arm][cell] = result
    rows = [dict(owner=i, arm=a, cell=list(c), slot=s, result=panels[i][a][c])
            for s, i, c, a in assignment(allocate(SEED))]
    return retest(groups, SEED, old, rows), release(groups, panels)


class RetestAuditTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups = build("3"*64)["main35"]
        cls.old = earlier(cls.groups)
        cls.recovered, cls.summary = sample(cls.groups, cls.old, RECOVER)
        cls.caught, cls.other = sample(cls.groups, cls.old, CATCH_UP)

    def test_same_arm_transitions_and_overall_bills_opposite_destinations(self):
        self.assertEqual(self.summary, self.other)
        self.assertEqual(self.recovered["choices"], self.caught["choices"])
        for report, dest in ((self.recovered, "both_adjust"), (self.caught, "both_repeat")):
            counts = audit_retest(report, baseline(), self.summary)[KEY]
            self.assertEqual((counts["earlier_loss"], counts["later_loss"], counts["repeated"]), (5, 5, 0))
            self.assertEqual(counts["destinations"][dest], 5)
            self.assertEqual(sum(counts["origins"].values()), 5)
            self.assertEqual(counts["comparable_both"], 32)

    def test_unavailable_is_not_adjustment(self):
        missing = {(1, "facts", ORIGINAL): ABSENT, (2, "procedure", REPRICED): ABSENT,
                   (3, "procedure", (True, 1, 0)): ABSENT}
        r, s = sample(self.groups, self.old, PRIOR, missing)
        result = audit_retest(r, baseline(), s)[KEY]
        self.assertEqual(result["comparable_both"], 30)
        self.assertEqual(result["destinations"], dict(harm=3, both_repeat=0, both_adjust=0,
                                                       benefit=0, outside=1, miss=1))
        self.assertEqual(result["conflicts_among_repeats"], dict(letter=0, row=0, tie=2, incomplete_delivery=1))

    def test_mixed_outcomes_on_original_and_mirror_cells(self):
        from random import Random
        rng = Random(654)
        changes = {}
        for g in self.groups:
            choices = [fixture(g, lambda p, n, r: False), fixture(g, lambda p, n, r: True)]
            for a, c in product(ARMS, choices[0]):
                k = rng.randrange(9)
                changes[g["owner"], a, c] = ABSENT if k == 8 else choices[k % 2][c]
        r, s = sample(self.groups, self.old, PRIOR, changes)
        out = audit_retest(r, baseline(), s)
        self.assertEqual(len(out), 3)
        self.assertLess(out[KEY]["comparable_both"], 32)

    def test_reject_contamination_invalid_types_and_inconsistent_totals(self):
        for path, value in (
                (("histories",), 31), (("private",), "no"),
                (("contrasts", KEY, "strict", "earlier_only"), 0),
                (("contrasts", KEY, "strict", "table", 0, 0), False),
                (("choices", "facts", "original", "table", 0, 0), 32.0),
                (("states", "choice", 1), "miss")):
            with self.subTest(path=path):
                report = deepcopy(self.recovered)
                target = report
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] = value
                with self.assertRaises(ValueError):
                    audit_retest(report, baseline(), self.summary)

    def test_reject_change_in_prior_or_wrong_fresh_release(self):
        wrong = baseline()
        wrong["scientific"]["assigned"]["cells"]["2-changed"]["totals"]["procedure"]["old"] += 1
        with self.assertRaises(ValueError):
            audit_retest(self.recovered, wrong, self.summary)
        _, other = sample(self.groups, self.old, ("both_adjust",)*3)
        with self.assertRaises(ValueError):
            audit_retest(self.recovered, baseline(), other)

    def test_reject_reassigning_conflicts_within_valid_totals(self):
        wrong = deepcopy(self.recovered)
        m = wrong["contrasts"][KEY]["repeat_by_conflict"]
        m[1][2] -= 1
        m[1][0] += 1
        with self.assertRaises(ValueError):
            audit_retest(wrong, baseline(), self.summary)

    def test_reject_moving_recurrence_into_unavailable_row(self):
        wrong = deepcopy(self.recovered)
        m = wrong["contrasts"][KEY]["repeat_by_conflict"]
        m[1][2] -= 1
        m[4][2] += 1
        with self.assertRaises(ValueError):
            audit_retest(wrong, baseline(), self.summary)

    def test_reversal_is_a_change_in_both_arms(self):
        group = self.groups[0]
        old = fixture(group, lambda p, n, r: False)
        alternate = fixture(group, lambda p, n, r: True)
        changes = {(1, "procedure", REPRICED): alternate[REPRICED],
                   (1, "facts", REPRICED): old[REPRICED]}
        r, s = sample(self.groups, self.old, PRIOR, changes)
        out = audit_retest(r, baseline(), s)[KEY]
        self.assertEqual((out["repeated"], out["destinations"]["benefit"]), (4, 1))
        self.assertEqual(out["conflicts_among_repeats"]["tie"], 4)

    def test_conflict_signs_link_only_to_complete_conflicts(self):
        changes = {}
        for i, rule in ((1, lambda p, n, r: n), (2, lambda p, n, r: r)):
            for cell, action in fixture(self.groups[i-1], rule).items():
                if cell[1] != cell[2]:
                    changes[i, "procedure", cell] = action
        r, s = sample(self.groups, self.old, PRIOR, changes)
        out = audit_retest(r, baseline(), s)[KEY]["conflicts_among_repeats"]
        self.assertEqual(out, dict(letter=1, row=1, tie=3, incomplete_delivery=0))
