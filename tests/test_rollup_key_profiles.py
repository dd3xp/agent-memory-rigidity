"""Counterexamples involving complete synthetic panels of the closed v66 design."""

import json
from unittest import TestCase

from rigidity_benchmark import rollup_key_design as d, rollup_key_score as primary
from rigidity_benchmark.awm64_design import build
from rigidity_benchmark.rollup_key_profiles import summarize
from rigidity_benchmark.rollup_key_recount import reconcile
from tests.test_rollup_key_invoice import PAIR, SEED, choices


def coupled(owner, cell):
    """Half always reuse the field vector. Half change from conditional to cheap."""
    if owner % 2 == 0:
        return "key"
    return "cheap" if cell[0] else "fallback"


def separated(owner, cell):
    """Swap the entire repriced side between partners, without changing its marginal."""
    return coupled(owner + int(cell[0]), cell)


class ProfileTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups = build("3"*64)["main35"]
        cls.lookup = choices(cls.groups)
        cls.schedule = list(d.assignment(d.blocks(SEED)))

    def run_case(self, policy, *, reconcile_primary=False):
        rows = []
        panels = {o: {a: {} for a in d.ARMS} for o in range(1, 33)}
        for slot, owner, cell, arm in self.schedule:
            kind = policy(owner, cell, arm)
            if kind == "fallback":
                direct = self.lookup[owner, cell, "cheap_without_translation"]
                kind = "cheap_without_translation" if direct["action"]["delivered"] else "cheap"
            if kind == "invalid":
                job = d.order(self.groups[owner-1], SEED, cell)
                result = primary.apply(job, None, "invalid")
            else:
                result = self.lookup[owner, cell, kind]
            panels[owner][arm][cell] = result
            rows.append(dict(slot=slot, owner=owner, arm=arm, cell=list(cell), result=result))
        profiles = summarize(self.groups, SEED, rows)
        if reconcile_primary:
            primary_table = primary.aggregate(self.groups, SEED, panels)
            return primary_table, reconcile(self.groups, SEED, rows, primary_table), profiles
        return profiles

    def test_identical_registered_outputs_different_histories(self):
        def run(assignment):
            return self.run_case(lambda o, c, a: assignment(o, c) if a == "procedure" else "cheap",
                                 reconcile_primary=True)

        left, accounts, first = run(coupled)
        right, others, second = run(separated)
        self.assertEqual(left, right)
        self.assertEqual(accounts, others)
        self.assertEqual(left["conclusion"], dict(leading="key", accompanied_by_excess_cost=True))
        bill = accounts["overlaps"][PAIR]["combined"]
        self.assertEqual((bill["higher"], bill["lower"], bill["net"]), (80, 0, 960))
        self.assertEqual(bill["residual_range"], [384, 960])
        one = first["conditions"]["procedure"]
        two = second["conditions"]["procedure"]
        self.assertEqual(one["prices"], two["prices"])
        self.assertEqual(one["profiles"]["key"]["both"], 16)
        self.assertEqual(one["profiles"]["key"]["neither"], 16)
        self.assertEqual(two["profiles"]["key"]["both"], 0)
        self.assertEqual(two["profiles"]["key"]["original_only"], 16)
        self.assertEqual(two["profiles"]["key"]["repriced_only"], 16)
        self.assertEqual(first["comparisons"][PAIR]["matches"]["key"]["focus_only"], 16)
        self.assertEqual(second["comparisons"][PAIR]["matches"]["key"]["focus_only"], 0)

    def test_feasibility_fallback_uses_today_only_and_matches_eight_cells(self):
        data = self.run_case(lambda o, c, a: "fallback")["conditions"]["facts"]
        self.assertEqual(data["profiles"]["convert_if_infeasible"]["both"], 32)
        self.assertEqual(data["profiles"]["cheap"]["disagreements"][2], 32)
        self.assertEqual(data["profiles"]["key"]["disagreements"][2], 32)
        self.assertEqual(data["all_untranslated"], 0)

    def test_submit_without_any_conversion_can_be_rejected(self):
        data = self.run_case(lambda o, c, a: "cheap_without_translation")
        arm = data["conditions"]["procedure"]
        self.assertEqual((arm["all_untranslated"], arm["all_submitted"]), (32, 32))
        self.assertEqual((arm["complete"], arm["incomplete"]), (0, 32))
        self.assertEqual(sum(arm["profiles"]["name"]["disagreements"]), 0)
        self.assertEqual(data["comparisons"][PAIR]["joint"], 0)

    def test_same_at_one_price_is_distinct_from_same_at_both(self):
        arm = self.run_case(lambda o, c, a: "cheap")["conditions"]["facts"]
        self.assertEqual(arm["profiles"]["numeric_a"]["original_only"], 32)
        self.assertEqual(arm["profiles"]["numeric_b"]["repriced_only"], 32)
        self.assertEqual(arm["profiles"]["cheap"]["both"], 32)
        self.assertEqual(arm["prices"]["original"]["matches"]["numeric_a"], 32)
        self.assertEqual(arm["other_complete"], 0)

    def test_joint_coverage_accounts_for_rejections_and_nonactions(self):
        def policy(o, cell, arm):
            if arm == "procedure" and o == 1 and cell == (True, 0, 1):
                return "invalid"
            if arm == "facts" and o == 2 and cell == (False, 1, 0):
                return "cheap_without_translation"
            return "name"

        report = self.run_case(policy)
        left, right = (report["conditions"][a] for a in ("procedure", "facts"))
        self.assertEqual((left["all_submitted"], right["all_submitted"]), (31, 32))
        self.assertEqual((left["complete"], right["complete"]), (31, 31))
        self.assertEqual(left["prices"]["original"]["complete"], 32)
        self.assertEqual(left["prices"]["repriced"]["complete"], 31)
        self.assertEqual(right["prices"]["original"]["complete"], 31)
        self.assertEqual(right["prices"]["repriced"]["complete"], 32)
        pair = report["comparisons"][PAIR]
        self.assertEqual((pair["joint"], pair["omitted"]), (30, 2))
        self.assertEqual(pair["matches"]["name"]["both"], 30)

    def test_one_exception_is_never_rounded_to_exact_reuse(self):
        data = self.run_case(lambda o, c, a: "cheap" if c == (False, 1, 1) else "key")
        arm = data["conditions"]["procedure"]
        self.assertEqual(arm["profiles"]["key"]["disagreements"][1], 32)
        self.assertEqual(arm["profiles"]["key"]["both"], 0)
        self.assertEqual(arm["other_complete"], 32)

    def test_no_individual_rows_and_no_implicit_history_weights(self):
        data = self.run_case(lambda o, c, a: separated(o, c))
        for arm in data["conditions"].values():
            for row in arm["profiles"].values():
                self.assertEqual(sum(row["disagreements"]), arm["complete"])
                self.assertEqual(row["both"], row["disagreements"][0])
        for pair in data["comparisons"].values():
            self.assertEqual(pair["joint"] + pair["omitted"], 32)
            self.assertTrue(all(sum(row.values()) == pair["joint"] for row in pair["matches"].values()))
        rendered = json.dumps(data)
        for label in ("formal-", "slot", "owner", "fields", "seed", "raw", "plan"):
            self.assertNotIn(label, rendered)
