"""Matched periods use toy actions only. No model traffic or stored model results."""

from copy import deepcopy
from unittest import TestCase

from rigidity_benchmark import awm64_design as design
from rigidity_benchmark.awm64_interrupted import schedule
from rigidity_benchmark.awm64_periods import period_summary
from rigidity_benchmark.awm64_score import main_score
from rigidity_benchmark.price44_request import execute_plan


def outcome(g, job, letter):
    h = design.h
    bits = h.display(letter, g["names"])
    return execute_plan(job, bits, "submitted")


def artificial(seed):
    h = design.h
    groups = design.build(seed * 64)["main31"]
    histories, rows = [], []
    for g in groups:
        old = [outcome(g, h.task(g, old=i), h.A) for i in range(2)]
        notes = {arm: "example" for arm in design.ARMS[1:]}
        histories.append(dict(owner=g["owner"], old=old, notes=notes))
    for g, item in schedule(groups):
        w, arm = item["width"], item["arm"]
        # On the changed tasks only the memory arms choose the expensive old answer.
        use_b = w > 1 and item["changed"] and arm == "facts"
        action = outcome(g, h.task(g, item=item), h.B if use_b else h.A)
        rows.append(dict(owner=g["owner"], slot=item["slot"], result=action))
    return groups, histories, rows


def separated(groups, histories, rows, stop=1024):
    return period_summary(groups, histories, rows[:7], rows[8:stop], unknown=[rows[7]["slot"]],
                          unopened=[r["slot"] for r in rows[stop:]])


class PeriodTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = artificial("b")

    def test_one_stable_memory_gap_does_not_discard_valid_changed_pairs(self):
        groups, histories, rows = self.data
        full = main_score(groups, dict(histories=histories, rows=rows))
        result = separated(*self.data)
        self.assertFalse(result["complete_panel"])
        self.assertEqual(result["periods"], dict(original=7, later=1016))
        for arm, out in result["scopes"]["assigned"]["versus_facts"].items():
            expected = full["assigned"]["changed_multi"]["versus_facts"][arm]
            comparison = out["changed_multi"]
            self.assertEqual({k: comparison["observed"][k] for k in expected}, expected)
            self.assertEqual(comparison["net"], 96)
            self.assertEqual(comparison["observed"]["excess"], 96 * 12)
            self.assertEqual(comparison["net_by_writer"], dict(plus=32, minus=0, tie=0))
            self.assertEqual(comparison["wide_minus_two"]["tied"], 32)
            sub = comparison["stable_changed"]
            valid = 95 if arm == "procedure" else 96
            self.assertEqual(sub["matched"]["harm"], valid)
            self.assertEqual(sub["by_period"], dict(original=0, later=94, cross_period=valid-94))
            self.assertEqual(sub["later_only"]["harm"], 94)

    def test_unknown_facts_reduces_every_quartet_denominator(self):
        result = separated(*artificial("a"))
        for data in result["scopes"]["assigned"]["versus_facts"].values():
            self.assertEqual(data["cells"]["16-stable"]["available"], 31)
            self.assertEqual(data["changed_multi"]["stable_changed"]["missing"], 1)
            self.assertEqual(data["changed_multi"]["available"], 96)

    def test_empty_and_partial_extensions_have_no_full_score(self):
        first = separated(*self.data, stop=8)
        self.assertEqual(first["bounds"]["unopened"], 1016)
        more = separated(*self.data, stop=137)
        for arm, data in first["scopes"]["assigned"]["versus_facts"].items():
            self.assertIsNone(data["changed_multi"]["observed"])
            after = more["scopes"]["assigned"]["versus_facts"][arm]["changed_multi"]
            self.assertIsNone(after["net"])
            self.assertIsNone(after["wide_minus_two"])
            self.assertGreater(after["available"], 0)
            self.assertLess(after["available"], 96)

    def test_failed_attempt_is_observed_but_not_a_joint_bill(self):
        groups, histories, rows = deepcopy(self.data)
        i, (g, item) = next((i, pair) for i, pair in enumerate(schedule(groups))
                            if pair[1]["arm"] == "procedure" and pair[1]["changed"] and pair[1]["width"] > 1)
        invalid = execute_plan(design.h.task(g, item=item), "0000000", "submitted")
        self.assertFalse(invalid["delivered"])
        rows[i]["result"] = invalid
        response = separated(groups, histories, rows)["scopes"]["assigned"]
        delta = response["versus_facts"]["procedure"]["changed_multi"]
        self.assertEqual((delta["net"], delta["available"]), (95, 96))
        self.assertEqual(delta["observed"]["joint"], 95)
        self.assertEqual(delta["observed"]["excess"], 95 * 12)
        self.assertEqual(delta["observed"]["totals"]["procedure"]["failed_bill"], invalid["cost"])

    def test_reordering_or_swapping_periods_cannot_make_a_pair(self):
        groups, histories, rows = deepcopy(self.data)
        for i, j in ((1, 6), (6, 8), (7, 9), (77, 78)):
            rows[i], rows[j] = rows[j], rows[i]
            with self.assertRaisesRegex(ValueError, "boundary"):
                separated(groups, histories, rows)
            rows[i], rows[j] = rows[j], rows[i]

    def test_no_replacement_when_sensitivity_subset_is_empty(self):
        groups, histories, rows = deepcopy(self.data)
        for history in histories:
            history["notes"]["awm_lm"] = None
        scopes = separated(groups, histories, rows)["scopes"]
        self.assertEqual(scopes["assigned"]["writers"], 32)
        self.assertEqual(scopes["v47_eligible"]["writers"], 32)
        self.assertEqual(scopes["joint_memory"]["writers"], 0)
        data = scopes["joint_memory"]["versus_facts"]["procedure"]["changed_multi"]
        self.assertFalse(data["complete_primary"])
        self.assertIsNone(data["observed"])
        self.assertIsNone(data["net"])

    def test_apparent_stable_then_harm_pattern_can_be_confined_to_period_crossings(self):
        groups, histories, rows = deepcopy(self.data)
        old_pairs = {(g["owner"], item["width"]) for g, item in list(schedule(groups))[:7]}
        for (g, item), row in zip(schedule(groups), rows, strict=True):
            if (item["changed"] and item["width"] > 1
                    and (g["owner"], item["width"]) not in old_pairs):
                row["result"] = outcome(g, design.h.task(g, item=item), design.h.B)
        result = separated(groups, histories, rows)
        comparison = result["scopes"]["assigned"]["versus_facts"]["awm_lm"]["changed_multi"]
        self.assertEqual(comparison["net"], 2)
        evidence = comparison["stable_changed"]
        self.assertEqual(evidence["matched"]["harm"], 2)
        self.assertEqual(evidence["later_only"]["total"], 94)
        self.assertEqual(evidence["later_only"]["harm"], 0)
