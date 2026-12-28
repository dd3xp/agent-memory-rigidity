"""Closure-style reconciliation on wholly artificial choices. No files or model calls."""

from copy import deepcopy
from itertools import product
from math import comb
import json
from random import Random
from unittest import TestCase
from unittest.mock import patch

from rigidity_benchmark import rollup_key_design as d, rollup_key_score as primary
from rigidity_benchmark.awm64_design import build
from rigidity_benchmark.rollup_key_ambiguity import audit
from rigidity_benchmark.rollup_key_recount import _pvalue, reconcile
from rigidity_benchmark.rollup_output_keys import examples, layouts


SEED = "2"*64
PAIR = "procedure_vs_facts"


def choices(groups):
    lookup = {}
    for g in groups:
        owner = g["owner"]
        layout = layouts()[d.layout_ids(SEED)[owner-1]]
        for flags, policy, raw, action in examples(g, layout):
            cell = (flags[0], int(flags[1]), int(flags[2]))
            lookup[owner, cell, policy] = dict(raw=raw, action=action)
    return lookup


class InvoiceTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups = build("3"*64)["main35"]
        cls.choices = choices(cls.groups)
        cls.schedule = list(d.assignment(d.blocks(SEED)))

    def batch(self, strategy):
        records = []
        panels = {g["owner"]: {arm: {} for arm in d.ARMS} for g in self.groups}
        for slot, owner, cell, arm in self.schedule:
            policy = strategy(owner, cell, arm)
            if (owner, cell, policy) in self.choices:
                outcome = deepcopy(self.choices[owner, cell, policy])
            else:
                job = d.order(self.groups[owner-1], SEED, cell)
                raw, status = policy
                outcome = primary.apply(job, raw, status)
            records.append(dict(slot=slot, owner=owner, cell=list(cell), arm=arm, result=outcome))
            panels[owner][arm][cell] = outcome
        return records, primary.aggregate(self.groups, SEED, panels)

    def fixture(self, strategy="key", affected=32):
        return self.batch(lambda i, c, arm: strategy if i <= affected and arm == "procedure" else "cheap")

    def check_recount(self, data):
        rows, summary = data
        result = reconcile(self.groups, SEED, rows, summary)
        self.assertEqual(result["overlaps"], audit(summary))
        for pair, by_price in result["spending"].items():
            for price, items in by_price.items():
                for k in ("count", "focus", "reference"):
                    self.assertEqual(items["all"][k], sum(items[x][k] for x in
                                     ("both", "focus_only", "reference_only", "neither")))
                self.assertEqual(items["all"]["count"], 128)
                for side, arm in zip(("focus", "reference"), pair.split("_vs_"), strict=True):
                    census = summary["conditions"][arm][price]["all"]
                    self.assertEqual(items[side+"_rejected_charges"], census["rejected_charges"])
                    self.assertEqual(items["all"][side], sum(census[x+"_charges"] for x in
                                     ("cheap", "costly", "rejected", "not_submitted")))
                joint = items["both"]
                overlap = result["overlaps"][pair][price]
                self.assertEqual(joint["count"], overlap["joint"])
                self.assertEqual(joint["focus"]-joint["reference"] if joint["count"] else None, overlap["net"])
        return result

    def test_recompute_without_primary_executor_translator_or_scorer(self):
        data = self.fixture()
        with patch.object(primary, "execute_plan", side_effect=AssertionError), \
                patch.object(primary, "translate", side_effect=AssertionError), \
                patch.object(primary, "aggregate", side_effect=AssertionError), \
                patch.object(primary, "verify", side_effect=AssertionError):
            report = self.check_recount(data)
        combined = report["overlaps"][PAIR]["combined"]
        self.assertEqual(combined["higher_compatible"], 64)
        self.assertEqual(combined["higher_incompatible"], 64)
        self.assertEqual(combined["residual_range"], [768, 1536])

    def test_exact_six_test_boundary_and_no_tie_vote(self):
        for n in (0, 7, 8, 32):
            data = self.fixture("name", n)
            self.check_recount(data)
            self.assertEqual(data[1]["conclusion"]["leading"], "name" if n >= 8 else None)

    def test_all_three_arms_with_mixed_outcomes_and_asymmetric_price_responses(self):
        rng = Random(260628)
        menu = ["cheap", "cheap", "name", "key", "cheap_without_translation",
                ("0000000", "submitted"), (None, "blocked"), (None, "invalid"), (None, "output_limit")]
        data = self.batch(lambda i, c, a: rng.choice(menu) if i > 4 else "cheap")
        items = self.check_recount(data)["spending"][PAIR]["original"]
        for kind in ("focus_only", "reference_only", "both", "neither"):
            self.assertGreater(items[kind]["count"], 0)

    def test_all_128_vectors_with_zero_and_seven_selected(self):
        vectors = iter("".join(t) for t in product("01", repeat=7))
        data = self.batch(lambda i, c, a: (next(vectors), "submitted")
                          if a == "procedure" and not c[0] else "cheap")
        self.check_recount(data)

    def test_all_spending_can_reverse_the_sign_of_the_matched_loss(self):
        def strategy(i, c, arm):
            if arm == "procedure" and i == 1:
                if c == (False, 0, 1):
                    return "key"
                if c == (False, 1, 0):
                    return None, "invalid"
            return "cheap"

        report = self.check_recount(self.batch(strategy))
        items = report["spending"][PAIR]["original"]
        self.assertEqual(items["reference_only"], dict(count=1, focus=0, reference=22))
        self.assertEqual(items["all"]["focus"] - items["all"]["reference"], -10)
        self.assertEqual(report["overlaps"][PAIR]["original"]["net"], 12)

    def test_counting_two_tails_for_all_possible_vote_counts(self):
        for n in range(33):
            for x in range(n+1):
                tail = sum(comb(n, j) for j in range(min(x, n-x)+1))
                expected = min(1, 12*tail/2**n) if n else None
                self.assertEqual(_pvalue(x, n-x), expected)

    def test_rejected_at_the_cheap_tariff_is_still_billed_and_unmatched(self):
        job = d.order(self.groups[0], SEED, (False, 0, 0))
        for bits in product("01", repeat=7):
            raw = "".join(bits)
            action = primary.apply(job, raw, "submitted")["action"]
            if not action["delivered"] and action["cost"] == 22:
                break
        else:
            self.fail("Expected at least one rejected choice charged 22")
        data = self.batch(lambda i, c, a: (raw, "submitted")
                          if i == 1 and c == (False, 0, 0) and a == "procedure" else "cheap")
        report = self.check_recount(data)
        price = report["spending"][PAIR]["original"]
        self.assertEqual(price["reference_only"], dict(count=1, focus=22, reference=22))
        self.assertEqual(price["focus_rejected_charges"], 22)
        self.assertEqual(price["both"]["count"], 127)
        self.assertEqual(report["overlaps"][PAIR]["original"]["net"], 0)

    def test_empty_match_is_distinct_from_zero_and_submission_absence(self):
        data = self.fixture((None, "output_limit"))
        report = self.check_recount(data)
        overlap = report["overlaps"][PAIR]["combined"]
        self.assertIsNone(overlap["net"])
        self.assertIsNone(overlap["residual_range"])
        self.assertEqual(report["spending"][PAIR]["repriced"]["reference_only"],
                         dict(count=128, focus=0, reference=2816))

    def test_no_complete_histories_despite_some_deliveries(self):
        data = self.fixture("cheap_without_translation")
        self.check_recount(data)
        self.assertIsNone(data[1]["comparisons"][PAIR]["tests"]["key"]["complete_mean"])

    def test_mismatched_roster_cell_order_seed_and_duplicate_slot(self):
        rows, summary = self.fixture()
        for bad in (rows[:-1], rows + rows[:1], rows[::-1], [rows[1], *rows[1:]]):
            with self.assertRaises(ValueError):
                reconcile(self.groups, SEED, bad, summary)
        with self.assertRaises(ValueError):
            reconcile(self.groups, "4"*64, rows, summary)
        for k, value in (("owner", float(rows[0]["owner"])), ("cell", [0, 0, 0]),
                         ("arm", "extra"), ("unexpected", "ignored")):
            with self.assertRaises(ValueError):
                reconcile(self.groups, SEED, [dict(rows[0], **{k: value}), *rows[1:]], summary)

    def test_substituted_line_items_even_if_total_matches(self):
        rows, summary = self.fixture()
        bill = rows[0]["result"]["action"]
        charges = bill["charges"].copy()
        a = min(charges, key=charges.get)
        b = max(charges, key=charges.get)
        charges[a], charges[b] = charges[b], charges[a]
        self.assertEqual(sum(charges.values()), bill["cost"])
        self.assertNotEqual(charges, bill["charges"])
        for field, value in (("charges", charges), ("totals", dict(bill["totals"], volume=0)),
                             ("operations", 7.0), ("delivered", 1), ("status", "invalid"), ("plan", "0000000")):
            first = deepcopy(rows[0])
            first["result"]["action"][field] = value
            with self.assertRaises(ValueError):
                reconcile(self.groups, SEED, [first, *rows[1:]], summary)

    def test_no_missing_or_unknown_action_or_extra_private_content(self):
        rows, summary = self.fixture()
        for result in (None, {}, dict(raw=None, action=dict(status="unknown")),
                       dict(rows[0]["result"], raw="111101i"), dict(rows[0]["result"], extra="sensitive")):
            with self.assertRaises(ValueError):
                reconcile(self.groups, SEED, [dict(rows[0], result=result), *rows[1:]], summary)

    def test_summary_tampering_including_edges_and_sensitivity(self):
        rows, summary = self.fixture()
        for path in ("tests/key/adjusted_p", "tests/name_minus_key/sensitivity", "tests/key/direction",
                     "edges_by_price/repriced/name/joint", "edges/key/reference_a_to_b", "bills/both/original/net"):
            bad = deepcopy(summary)
            target = bad["comparisons"][PAIR]
            *parts, leaf = path.split("/")
            for key in parts:
                target = target[key]
            target[leaf] = -999
            with self.assertRaises(ValueError):
                reconcile(self.groups, SEED, rows, bad)

    def test_fixed_output_schema_and_no_record_identifiers(self):
        report = self.check_recount(self.fixture())
        self.assertEqual(set(report), {"spending", "overlaps"})
        rendered = json.dumps(report)
        for forbidden in ("formal-", "owner", "seed", "fields", "slot", "stream", "action", "plan"):
            self.assertNotIn(forbidden, rendered)
