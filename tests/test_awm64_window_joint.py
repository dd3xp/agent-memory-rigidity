"""Purely synthetic checks for the joint table on the interrupted 3.1 branch."""

from copy import deepcopy
from itertools import product
import json
from unittest import TestCase

from rigidity_benchmark import openness47_design as design
from rigidity_benchmark.awm64_design import ARMS
from rigidity_benchmark.awm64_interrupted import schedule
from rigidity_benchmark.awm64_transitions import price_response
from rigidity_benchmark.awm64_window_effects import window_effects
from rigidity_benchmark.awm64_window_joint import _joint, _possible, joint_price_response
from rigidity_benchmark.price44_request import execute_plan
from tests.test_awm64_periods import artificial


def sheet(changed, gaps=()):
    cells = dict.fromkeys(product((False, True), ARMS), ("old", 22, 3))
    for method, value in zip(ARMS, changed, strict=True):
        cells[True, method] = (value, None, 3)
    for key in gaps:
        cells[key] = None
    return 2, True, True, cells


class PartialIdentification(TestCase):
    def test_same_gap_cannot_supply_the_numerator_while_leaving_the_denominator(self):
        # Stable AWM gap. If eligible this sheet can only be a procedure-only repeat.
        isolated = ("alternative", "old", "alternative", "alternative")
        adjusted = ("alternative",) * 4
        rows = [sheet(adjusted), sheet(isolated, [(False, "awm_lm")])]
        outcome = _joint(rows)
        self.assertEqual(outcome["patterns"], {"000": 1})
        self.assertEqual(outcome["denominator_bounds"], [1, 2])
        self.assertEqual(outcome["sole_old"]["procedure"],
                         dict(count=[0, 1], rate_extrema=[[0, 1], [1, 2]]))

    def test_gaps_do_not_always_change_eligibility(self):
        changed = ("alternative",) * 4
        rows = [sheet(changed, [(True, "procedure")]),
                sheet(("old",) * 4, [(False, "facts")])]
        out = _joint(rows)
        self.assertEqual(out["denominator_bounds"], [1, 1])
        self.assertEqual(out["complete"], 0)
        self.assertEqual(out["shared_stable_facts_adjusted"], 0)
        self.assertEqual(out["sole_old"]["procedure"]["rate_extrema"], [[0, 1], [1, 1]])
        self.assertEqual(out["sole_old"]["awm_lm"]["count"], [0, 0])

    def test_two_unknowns_in_one_sheet_and_unavailable_rate(self):
        group = sheet(("alternative",) * 4, [(False, "facts"), (True, "awm_rule")])
        self.assertEqual(_possible(2, group[3]), {"outside", "000", "001", "miss"})
        self.assertEqual(_possible(8, group[3]), {"outside", "000", "001", "miss", "other"})
        table = _joint([group])
        self.assertEqual(table["incomplete"], 1)
        self.assertTrue(table["zero_denominator_possible"])
        self.assertEqual(table["sole_old"]["awm_rule"]["rate_extrema"], [[0, 1], [1, 1]])
        for scope in ([], [sheet(("old",) * 4)]):
            self.assertIsNone(_joint(scope)["sole_old"]["procedure"]["rate_extrema"])

    def test_equal_marginal_losses_need_not_be_the_same_changed_jobs(self):
        b, a = "alternative", "old"
        overlap = _joint([sheet((b, a, a, b)), sheet((b, b, b, b))])
        split = _joint([sheet((b, a, b, b)), sheet((b, b, a, b))])
        for data in (overlap, split):
            self.assertEqual([sum(n for code, n in data["patterns"].items() if code[i] == "1")
                              for i in range(3)], [1, 1, 0])
        self.assertEqual(overlap["sole_old"]["procedure"]["count"], [0, 0])
        self.assertEqual(split["sole_old"]["procedure"]["count"], [1, 1])

    def test_symmetric_solo_patterns_and_explicit_misses(self):
        b, a = "alternative", "old"
        rows = [sheet((b, a, b, b)), sheet((b, b, a, b)), sheet((b, b, b, a)),
                sheet((b, a, "miss", b)), sheet((b, a, a, b))]
        out = _joint(rows)
        self.assertEqual(out["patterns"], {"100": 1, "010": 1, "001": 1, "110": 1, "miss": 1})
        for method in ARMS[1:]:
            self.assertEqual(out["sole_old"][method]["count"], [1, 1])


def periods(rows):
    return [(rows[:7], rows[7]["slot"]), (rows[8:10], rows[10]["slot"]), (rows[11:], None)]


class JointAccounting(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups, cls.histories, cls.rows = artificial("b")
        for i, ((group, item), row) in enumerate(zip(schedule(cls.groups), cls.rows, strict=True)):
            if i < 12 or item["width"] == 1:
                continue
            job = design.task(group, item=item)
            if i % 19 == 0:
                row["result"] = execute_plan(job, None, "invalid")
            elif i % 17 == 0:
                row["result"] = execute_plan(job, "0000000", "submitted")
            elif i % 13 == 0 or item["changed"] and item["arm"].startswith("awm"):
                if i % 13 == 0:
                    bits = sorted(design.feasible(job))[1]
                else:
                    bits = design.display(design.B, group["names"])
                row["result"] = execute_plan(job, bits, "submitted")
        cls.windows = periods(cls.rows)
        cls.effects = window_effects(cls.groups, cls.histories, cls.windows)

    def test_matches_the_original_scorer_on_wholly_observed_widths(self):
        out = joint_price_response(self.groups, self.histories, self.windows,
                                   json.loads(json.dumps(self.effects)))
        full = price_response(self.groups, dict(histories=self.histories, rows=self.rows))["assigned"]
        total = out["assigned"]["pooled"]
        self.assertEqual(total["assigned"], 96)
        self.assertEqual(total["complete"] + total["incomplete"], 96)
        self.assertGreater(total["patterns"]["miss"], 0)
        self.assertGreater(total["patterns"]["other"], 0)
        self.assertGreater(total["patterns"]["100"], 0)
        self.assertEqual(out["assigned"], out["both_practices_and_all_memories"])
        touched = set()
        for width, counts in full.items():
            part = out["assigned"]["by_width"][width]
            actual = counts["shared_stable_facts_adjusted"]
            low, high = part["denominator_bounds"]
            self.assertTrue(low <= actual <= high)
            for method, pattern in zip(ARMS[1:], ("100", "010", "001"), strict=True):
                lo, hi = part["sole_old"][method]["count"]
                self.assertTrue(lo <= counts["patterns"].get(pattern, 0) <= hi)
            if not part["incomplete"]:
                touched.add(width)
                self.assertEqual(part["patterns"], counts["patterns"])
        self.assertTrue(touched)
        for word in ("owner", "slot", "saved_experience", "example", "sha256"):
            self.assertNotIn(word, json.dumps(out))

    def test_success_and_artifact_filters_are_separate(self):
        histories = deepcopy(self.histories)
        histories[1]["notes"]["awm_rule"] = None
        histories[2]["old"][0] = execute_plan(design.task(self.groups[2], old=0), None, "blocked")
        out = joint_price_response(self.groups, histories, self.windows,
                                   window_effects(self.groups, histories, self.windows))
        self.assertEqual(out["assigned_repriced_memory_triples"], 93)
        self.assertEqual(out["both_practices_and_all_memories"]["pooled"]["assigned"], 90)
        self.assertEqual(out["assigned"]["pooled"]["assigned"], 96)

    def test_fail_closed_on_bad_inputs_or_inconsistent_aggregate(self):
        for change in ("bill", "short", "gap", "order", "score", "period", "failure"):
            windows = deepcopy(self.windows)
            summary = deepcopy(self.effects)
            data = summary["scopes"]["assigned"]["procedure"]
            if change == "bill":
                windows[2][0][-1]["result"]["cost"] += 1
            elif change == "short":
                windows[2][0].pop()
            elif change == "gap":
                windows[0] = (windows[0][0], windows[1][1])
            elif change == "order":
                windows[1][0].reverse()
            elif change == "score":
                data["contrast"]["excess"] += 12
            elif change == "period":
                data["by_period"]["3"]["transitions"]["benefit"] += 1
            else:
                data["contrast"]["totals"]["facts"]["failed_bill"] += 1
            with self.subTest(change=change), self.assertRaises(ValueError):
                joint_price_response(self.groups, self.histories, windows, summary)
