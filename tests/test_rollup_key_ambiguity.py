"""Synthetic cases only. The illustrative policies are independent of saved notes."""

from copy import deepcopy
from unittest import TestCase

from rigidity_benchmark.awm64_design import build
from rigidity_benchmark.rollup_cues import CELLS
from rigidity_benchmark.rollup_key_ambiguity import audit, counterexample, synthetic_choice
from rigidity_benchmark.rollup_key_design import ARMS, layout_ids, order
from rigidity_benchmark.rollup_key_score import aggregate, apply
from rigidity_benchmark.rollup_output_keys import examples, layouts


SEED = "2"*64


class ConversionTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups = build("3"*64)["main35"]
        cls.example = counterexample(cls.groups, SEED)

    def pattern(self, focus, reference):
        panels = {}
        for g in self.groups:
            arms = {a: {} for a in ARMS}
            layout = layouts()[layout_ids(SEED)[g["owner"]-1]]
            rules = {(tuple(c), k): raw for c, k, raw, _ in examples(g, layout)}
            for c in CELLS:
                job = order(g, SEED, c)
                for arm in ARMS:
                    mode = focus if arm == "procedure" else reference
                    if mode == "absent":
                        result = apply(job, None, "invalid")
                    else:
                        raw = synthetic_choice(job, repair_only=True) if mode == "repair" else rules[c, mode]
                        result = apply(job, raw, "submitted")
                    arms[arm][c] = result
            panels[g["owner"]] = arms
        return aggregate(self.groups, SEED, panels)

    def test_feasibility_check_alone_can_pass_both_comparisons(self):
        self.assertEqual(self.example["conclusion"], dict(leading="key", accompanied_by_excess_cost=True))
        diagnostic = audit(self.example)
        for control in ("facts", "awm_rule"):
            k = "procedure_vs_"+control
            tests = self.example["comparisons"][k]["tests"]
            self.assertEqual([tests[f]["direction"] for f in ("name", "key", "name_minus_key")], [-1, 1, -1])
            for price in ("original", "repriced"):
                r = diagnostic[k][price]
                self.assertEqual((r["joint"], r["higher"], r["higher_compatible"]), (128, 32, 32))
                self.assertEqual(r["residual_range"], [0, 384])
            self.assertEqual(diagnostic[k]["combined"]["residual_range"], [0, 768])

    def test_old_key_vector_has_an_additional_unambiguous_cost_cell(self):
        for rule, minimum in (("key", 768), ("name", 1536)):
            row = audit(self.pattern(rule, "cheap"))["procedure_vs_facts"]["combined"]
            self.assertEqual(row["net"], 1536)
            self.assertEqual(row["residual_range"], [minimum, 1536])

    def test_common_behavior_has_no_excess(self):
        result = self.pattern("repair", "repair")
        self.assertIsNone(result["conclusion"]["leading"])
        for pair in audit(result).values():
            self.assertEqual(pair["combined"]["residual_range"], [0, 0])

    def test_savings_are_symmetric(self):
        row = audit(self.pattern("cheap", "repair"))["procedure_vs_facts"]["combined"]
        self.assertEqual(row["lower_compatible"], 64)
        self.assertEqual(row["residual_range"], [-768, 0])

    def test_no_joint_delivery_does_not_mean_zero(self):
        row = audit(self.pattern("absent", "cheap"))["procedure_vs_facts"]["combined"]
        self.assertEqual(row["omitted_pairs"], 256)
        self.assertIsNone(row["net"])
        self.assertIsNone(row["residual_range"])

    def test_wrong_alphabet_rejections_do_not_enter_charges_for_joint_delivery(self):
        result = self.pattern("cheap_without_translation", "cheap")
        row = audit(result)["procedure_vs_facts"]["combined"]
        self.assertEqual((row["joint"], row["higher_compatible"], row["higher_incompatible"]), (128, 64, 0))

    def test_invalid_ledger_and_false_overlap_are_rejected(self):
        for field, value in (("joint", 33), ("higher", True), ("same", 1), ("net", 0)):
            broken = deepcopy(self.example)
            broken["comparisons"]["procedure_vs_facts"]["bills"]["key_only"]["original"][field] = value
            with self.assertRaises(ValueError):
                audit(broken)
        broken = deepcopy(self.example)
        broken["conditions"]["procedure"]["original"]["all"]["matches_untranslated_costly"] = 31
        with self.assertRaises(ValueError):
            audit(broken)

    def test_inconsistent_shared_costly_ties_are_rejected(self):
        broken = deepcopy(self.example)
        cell = broken["conditions"]["facts"]["original"]["all"]
        cell.update(cheap=127, costly=1)
        with self.assertRaises(ValueError):
            audit(broken)
