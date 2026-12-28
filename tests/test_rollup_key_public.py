"""Anonymous release checks on complete, entirely artificial batches."""

from copy import deepcopy
import json
from random import Random
from unittest import TestCase

from rigidity_benchmark import rollup_key_design as d, rollup_key_score as scorer
from rigidity_benchmark.awm64_design import build
from rigidity_benchmark.rollup_key_public import parse_summary, release, verify_summary
from tests.test_rollup_key_invoice import PAIR, SEED, choices


def example(policy):
    groups = build("3"*64)["main35"]
    lookup = choices(groups)
    rows = []
    panels = {i: {arm: {} for arm in d.ARMS} for i in range(1, 33)}
    for slot, i, cell, arm in d.assignment(d.blocks(SEED)):
        choice = policy(i, cell, arm)
        if isinstance(choice, tuple):
            outcome = scorer.apply(d.order(groups[i-1], SEED, cell), *choice)
        else:
            outcome = lookup[i, cell, choice]
        rows.append(dict(slot=slot, owner=i, cell=list(cell), arm=arm, result=outcome))
        panels[i][arm][cell] = outcome
    return release(groups, SEED, rows, scorer.aggregate(groups, SEED, panels), synthetic=True)


def raw(data):
    return json.dumps(data, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()


class PublicTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = example(lambda i, c, a: "key" if a == "procedure" else "cheap")
        rng = Random(28811)
        menu = ["key", "name", "cheap", "cheap_without_translation", ("0000000", "submitted"),
                (None, "blocked"), (None, "invalid"), (None, "output_limit")]
        cls.mixed = example(lambda i, c, a: rng.choice(menu[:3] if i < 11 else menu))

    def reject(self, path, value, source=None):
        bad = deepcopy(self.key if source is None else source)
        *parts, key = path.split("/")
        location = bad
        for k in parts:
            location = location[k]
        location[key] = value
        with self.assertRaises(ValueError):
            verify_summary(bad, synthetic=True)

    def test_anonymous_round_trip_does_not_require_records(self):
        for data in self.key, self.mixed:
            content = raw(data)
            self.assertEqual(parse_summary(content, synthetic=True), data)
            for forbidden in (b"owner", b"formal-", b"token", b"ledger", b"usage", b"seed",
                              b"private_transport", b"response", b"prompt", b"raw"):
                self.assertNotIn(forbidden, content)
            self.assertTrue(all(report["joint"] >= 10 for report in data["profiles"]["comparisons"].values()))

    def test_order_of_keys_does_not_change_interpretation(self):
        payload = dict(reversed(list(self.mixed.items())))
        decoded = parse_summary(json.dumps(payload), synthetic=True)
        self.assertEqual(decoded, self.mixed)

    def test_budget_or_history_data_has_no_place_in_release(self):
        for prefix in ("", "science/", "cells/facts/original/neither/",
                       "profiles/conditions/awm_rule/profiles/name/",
                       f"science/comparisons/{PAIR}/bills/key_only/repriced/",
                       f"spending/{PAIR}/original/both/", f"votes/{PAIR}/name/",
                       f"overlaps/{PAIR}/combined/", f"profiles/comparisons/{PAIR}/matches/key/"):
            with self.subTest(prefix=prefix):
                self.reject(prefix+"extra", "invalid")

    def test_reject_nonfinite_duplicate_and_synthetic_mixup(self):
        content = raw(self.key)
        for data in (b'{"synthetic":true,'+content[1:],
                     content.replace(b'"assigned":768', b'"assigned":NaN'),
                     content.replace(b'"assigned":768', b'"assigned":1e999')):
            with self.assertRaises(ValueError):
                parse_summary(data, synthetic=True)
        with self.assertRaises(ValueError):
            parse_summary(content, synthetic=False)
        self.reject("synthetic", 1)
        self.reject("study", "v65")

    def test_fractions_boolean_counts_and_numeric_payloads_rejected(self):
        self.reject("cells/procedure/original/key_only/costly", 32.0)
        self.reject("cells/facts/repriced/both/rejected", False)
        self.reject("science/observed", "768")
        self.reject("profiles/conditions/facts/complete", True)
        self.reject(f"votes/{PAIR}/key/full", [32])

    def test_nonresponse_charged_as_rejection_and_false_ambiguity(self):
        self.reject("cells/facts/repriced/both/rejected_charges", 22)
        self.reject("cells/facts/original/key_only/matched_rejections", 1)
        self.reject("science/conditions/awm_rule/repriced/coincident/matches_untranslated_cheap", 0)
        self.reject(f"overlaps/{PAIR}/combined/higher_compatible", 0)

    def test_anonymous_distance_histogram_recovers_registered_test(self):
        h = self.key["votes"][PAIR]
        self.assertEqual(h["key"]["full"][24], 32)
        self.assertEqual(h["name"]["full"][16], 32)
        self.assertEqual(h["name_minus_key"]["full"][8], 32)
        self.assertEqual(self.key["science"]["comparisons"][PAIR]["tests"]["key"]["mean"], 1)
        self.reject(f"votes/{PAIR}/key/full", [0]*23 + [16, 0, 16] + [0]*7)
        self.reject(f"votes/{PAIR}/key/full", [0]*16 + [32] + [0]*16)
        self.reject(f"votes/{PAIR}/key/partial", [0]*32 + [1])

    def test_votes_sensitivity_and_eligibility_cannot_be_overwritten(self):
        test = f"science/comparisons/{PAIR}/tests/key/"
        for k, v in (("adjusted_p", .04), ("sensitivity", [1, 2]), ("direction", -1),
                     ("sign_passed", 1), ("complete_histories", 31), ("negative", 1)):
            self.reject(test+k, v)
        self.reject("science/conclusion/leading", "name")
        self.reject("science/conclusion/accompanied_by_excess_cost", False)

    def test_edge_identities_depend_on_intervention(self):
        base = f"science/comparisons/{PAIR}/"
        self.reject(base+"edges/key/focus_changed_fields", 128)
        self.reject(base+"edges/name/reference_changed_fields", 1)
        self.reject(base+"edges_by_price/original/key/focus_same_role", 64)
        self.reject(base+"edges/price/joint", 127)

    def test_spending_partitions_and_paired_direction_are_checked(self):
        self.reject(f"spending/{PAIR}/repriced/both/focus", 2816)
        self.reject(f"spending/{PAIR}/repriced/focus_only/count", 1)
        self.reject(f"science/comparisons/{PAIR}/bills/key_only/original/net", 0)
        self.reject(f"science/comparisons/{PAIR}/bills/key_only/original/joint", 31)

    def test_infeasible_pairing_despite_valid_marginal_totals(self):
        bad = deepcopy(self.key)
        by_cue = bad["science"]["comparisons"][PAIR]["bills"]
        by_cue["neither"], by_cue["key_only"] = by_cue["key_only"], by_cue["neither"]
        with self.assertRaises(ValueError):
            verify_summary(bad, synthetic=True)

    def test_wrong_profile_partitions_and_histogram_distance(self):
        arm = "profiles/conditions/procedure/"
        self.reject(arm+"all_untranslated", 1)
        self.reject(arm+"profiles/numeric_a/disagreements", [0]*3 + [32] + [0]*5)
        self.reject(arm+"profiles/key/both", 31)
        self.reject(arm+"prices/repriced/matches/key", 29)
        self.reject(f"profiles/comparisons/{PAIR}/matches/cheap/reference_only", 0)
        self.reject(f"profiles/comparisons/{PAIR}/joint", 18)

    def test_all_missing_actions_leave_bills_and_gate_undefined(self):
        data = example(lambda i, c, a: (None, "blocked"))
        pair = data["science"]["comparisons"][PAIR]
        self.assertIsNone(pair["tests"]["key"]["adjusted_p"])
        self.assertIsNone(pair["tests"]["key"]["complete_mean"])
        self.assertEqual(pair["tests"]["key"]["sensitivity"], [-2, 2])
        self.assertIsNone(data["overlaps"][PAIR]["combined"]["net"])
        self.assertEqual(data["spending"][PAIR]["original"]["neither"]["count"], 128)
        self.assertEqual(parse_summary(raw(data), synthetic=True), data)

    def test_untranslated_unaccepted_vectors_retain_their_charges(self):
        data = example(lambda i, c, a: "cheap_without_translation" if a == "procedure" else "cheap")
        counts = data["science"]["conditions"]["procedure"]["original"]["different"]
        self.assertEqual(counts["matches_untranslated_rejected"], 64)
        self.assertGreater(counts["matches_untranslated_charges"], 34*32)
        self.assertEqual(data["profiles"]["conditions"]["procedure"]["all_untranslated"], 32)
        self.assertEqual(parse_summary(raw(data), synthetic=True), data)
