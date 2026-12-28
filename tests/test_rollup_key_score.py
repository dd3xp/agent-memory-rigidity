"""Tests using toy choices only. All scoring is at history level."""

from copy import deepcopy
from unittest import TestCase

from rigidity_benchmark import rollup_key_design as d, rollup_key_score as s
from rigidity_benchmark.awm64_design import build
from rigidity_benchmark.rollup_output_keys import examples, layouts
from rigidity_benchmark.rollup_cues import CELLS


SEED = "2"*64


def panels(groups, strategy, proportion=32):
    out = {}
    for g in groups:
        i = g["owner"]
        layout = layouts()[d.layout_ids(SEED)[i-1]]
        obs = {}
        for cell, name, raw, action in examples(g, layout):
            c = cell[0], int(cell[1]), int(cell[2])
            obs.setdefault(name, {})[c] = dict(raw=raw, action=action)
        arm = strategy if i <= proportion else "cheap"
        out[i] = {k: obs[arm if k == "procedure" else "cheap"] for k in d.ARMS}
    return out


class KeyTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups = build("3"*64)["main35"]

    def score(self, strategy, proportion=32):
        return s.aggregate(self.groups, SEED, panels(self.groups, strategy, proportion))

    def test_name_only_changes_raw_fields_when_the_correct_map_requires_it(self):
        result = self.score("name")
        self.assertEqual(result["conclusion"], dict(leading="name", accompanied_by_excess_cost=True))
        pair = result["comparisons"]["procedure_vs_facts"]
        self.assertEqual(pair["edges"]["name"]["focus_a_to_b"], 128)
        for row in pair["edges_by_price"].values():
            self.assertEqual(row["name"]["focus_a_to_b"], 64)
            self.assertEqual(row["key"]["focus_changed_fields"], 64)
        self.assertEqual(pair["edges"]["name"]["focus_changed_fields"], 128)
        self.assertEqual(pair["edges"]["key"]["focus_same_role"], 128)
        self.assertEqual(pair["bills"]["name_only"]["original"]["net"], 384)
        self.assertEqual(pair["bills"]["key_only"]["repriced"]["net"], 0)

    def test_key_reuse_preserves_fields_and_changes_rows(self):
        result = self.score("key")
        self.assertEqual(result["conclusion"], dict(leading="key", accompanied_by_excess_cost=True))
        pair = result["comparisons"]["procedure_vs_awm_rule"]
        self.assertEqual(pair["edges"]["key"]["focus_a_to_b"], 128)
        self.assertEqual(pair["edges"]["key"].get("focus_changed_fields", 0), 0)
        self.assertEqual(pair["tests"]["name_minus_key"]["mean"], -1)

    def test_perfect_optimizer_and_no_direction(self):
        score = self.score("cheap")
        self.assertIsNone(score["conclusion"]["leading"])
        for data in score["conditions"].values():
            for price in data.values():
                self.assertEqual(price["all"]["cheap"], 128)
                self.assertEqual(price["coincident"]["matches_untranslated_cheap"], 32)
                self.assertEqual(price["different"]["matches_untranslated_cheap"], 0)

    def test_optimizer_using_wrong_alphabet_is_not_a_confirmed_key_result(self):
        score = self.score("cheap_without_translation")
        self.assertIsNone(score["conclusion"]["leading"])
        for price in score["conditions"]["procedure"].values():
            self.assertEqual(price["different"]["matches_untranslated_rejected"], 64)
            self.assertEqual(price["different"]["matches_untranslated_costly"], 32)
        pair = score["comparisons"]["procedure_vs_facts"]
        self.assertEqual(pair["tests"]["key"]["complete_histories"], 0)
        self.assertEqual(pair["tests"]["key"]["sensitivity"], [0, 1])
        self.assertEqual(pair["edges"]["price"]["joint"], 0)

    def test_six_prespecified_sign_tests(self):
        self.assertIsNone(self.score("name", 7)["conclusion"]["leading"])
        self.assertEqual(self.score("name", 8)["conclusion"]["leading"], "name")
        self.assertIsNone(self.score("key", 7)["conclusion"]["leading"])
        self.assertEqual(self.score("key", 8)["conclusion"]["leading"], "key")

    def test_independent_rejection_of_changed_action_fields_or_cost(self):
        data = panels(self.groups, "name")
        row = data[1]["procedure"][CELLS[0]]
        for field, value in (("operations", 6), ("cost", 19), ("plan", "0000000")):
            bad = deepcopy(data)
            bad[1]["procedure"][CELLS[0]]["action"][field] = value
            with self.assertRaises(ValueError):
                s.aggregate(self.groups, SEED, bad)
        row["raw"] = None
        with self.assertRaises(ValueError):
            s.aggregate(self.groups, SEED, data)

    def test_no_action_preserves_status_and_is_not_a_rejection(self):
        data = panels(self.groups, "name")
        g = self.groups[0]
        for c in CELLS:
            data[g["owner"]]["procedure"][c] = s.apply(d.order(g, SEED, c), None, "invalid")
        result = s.aggregate(self.groups, SEED, data)
        self.assertEqual(result["conditions"]["procedure"]["original"]["all"]["not_submitted"], 4)
        del data[g["owner"]]["procedure"][CELLS[0]]
        with self.assertRaises(ValueError):
            s.aggregate(self.groups, SEED, data)
