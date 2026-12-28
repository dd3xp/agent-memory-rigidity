"""Only synthetic actions and public definitions. Never open live or stored answers."""

from copy import deepcopy
from fractions import Fraction
import json
from math import comb
from unittest import TestCase

from rigidity_benchmark import openness47_design as design
from rigidity_benchmark.awm64_design import replica
from rigidity_benchmark.price44_request import execute_plan
from rigidity_benchmark.rollup_cue_design import allocate, assignment
from rigidity_benchmark.rollup_cue_edges import edges
from rigidity_benchmark.rollup_cue_mirrors import mirrors
from rigidity_benchmark.rollup_cue_public import _gate, from_verified_rows, public_summary, verify_summary
from rigidity_benchmark.rollup_cue_score import aggregate
from rigidity_benchmark.rollup_relabel import presentation
from tests.test_rollup_cues import fixture


KEY = "procedure_vs_facts"
ABSENT = execute_plan({}, None, "invalid")


def choose_price(p, n, r):
    return p


def choose_name(p, n, r):
    return n


def synthetic(groups, policy):
    result = {}
    for g in groups:
        facts = fixture(g, choose_price)
        proc = fixture(g, policy(g["owner"]))
        result[g["owner"]] = dict(facts=facts, procedure=proc, awm_rule=deepcopy(facts))
    return result


def reports(groups, panels):
    return aggregate(groups, panels), mirrors(groups, panels), edges(groups, panels)


def release(groups, panels):
    return public_summary(groups, panels, *reports(groups, panels))


class GateTest(TestCase):
    def test_all_nonnegative_sign_counts_in_32_histories(self):
        for pos in range(33):
            for neg in range(33-pos):
                n = pos+neg
                screen = _gate(dict(positive=pos, negative=neg), 2*(pos-neg))
                if not n:
                    self.assertIsNone(screen["two_sided_sign"])
                    self.assertIsNone(screen["four_test_adjusted"])
                    self.assertFalse(screen["available_positive"])
                    continue
                extreme = sum(comb(n, i) for i in range(n+1) if abs(2*i-n) >= abs(pos-neg))
                p = Fraction(extreme, 2**n)
                self.assertEqual(p, screen["two_sided_sign"])
                self.assertEqual(min(1, 4*p), screen["four_test_adjusted"])
                self.assertEqual(pos > neg and 80*p <= 1, screen["available_positive"])

    def test_positive_count_without_positive_mean_is_insufficient(self):
        data = _gate(dict(positive=9, negative=1), -2)
        self.assertFalse(data["available_positive"])
        data = _gate(dict(positive=14, negative=1), -2)
        self.assertLess(data["four_test_adjusted"], 0.05)
        self.assertFalse(data["available_positive"])


class InvoiceReleaseTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups = replica()["schedule"]
        cls.panels = synthetic(cls.groups, lambda i: choose_name)
        cls.raw = reports(cls.groups, cls.panels)
        cls.public = public_summary(cls.groups, cls.panels, *cls.raw)

    def test_reconstruct_role_and_amounts_by_price(self):
        data = json.loads(json.dumps(self.public))
        verify_summary(data)
        self.assertEqual(data["observed"], 768)
        main = data["science"]
        self.assertTrue(main["name_screen_passed"] and main["joint_directions_positive"])
        contrast = main["differences"][KEY]
        self.assertEqual(contrast["bill_difference"], 12*128)
        self.assertEqual(contrast["all_delivered_terms"]["name"]["sum_numerators"], 256)
        self.assertEqual(main["exact_patterns"]["procedure"], {"letters": 32})
        for phase in ("original", "repriced"):
            self.assertEqual(data["matched_bills"][KEY][phase], dict(focus=28*128, reference=22*128))
        self.assertEqual(data["edges"][KEY]["axes"]["name"]["complete"]["only_focus"], 128)

    def test_two_references_are_required(self):
        panels = deepcopy(self.panels)
        for p in panels.values():
            p["awm_rule"] = deepcopy(p["procedure"])
        data = release(self.groups, panels)
        self.assertFalse(data["science"]["name_screen_passed"])
        self.assertFalse(data["science"]["joint_directions_positive"])
        self.assertTrue(data["science"]["differences"][KEY]["tests"]["name"]["available_positive"])
        row = data["science"]["differences"]["procedure_vs_awm_rule"]
        self.assertEqual(row["tests"]["name"]["tied"], 32)
        self.assertEqual(row["bill_difference"], 0)

    def test_paid_failure_absence_and_reverse_switches(self):
        panels = synthetic(self.groups, lambda i: choose_price if i % 2 else choose_name)
        for g in self.groups:
            i = g["owner"]
            if i <= 8:
                panels[i]["facts"] = fixture(g, lambda p, n, r: not p)
            if i % 3 == 0:
                panels[i]["awm_rule"] = fixture(g, lambda p, n, r: p != r)
        g = next(g for g in self.groups if g["owner"] == 5)
        job = presentation(g, design.task(g, item=dict(width=2, changed=True)), 1, 1)
        invalid = execute_plan(job, "0000000", "submitted")
        self.assertFalse(invalid["delivered"])
        self.assertGreater(invalid["cost"], 0)
        panels[5]["procedure"][True, 1, 1] = invalid
        panels[6]["facts"][True, 0, 0] = ABSENT
        data = release(self.groups, panels)
        price = data["science"]["arms"]["procedure"]["repriced"]
        self.assertEqual((price["unknown"], price["nondelivery_cost"]), (0, invalid["cost"]))
        contrast = data["science"]["differences"][KEY]
        self.assertEqual((contrast["observed"], contrast["eight_joint"], contrast["repriced_joint"]), (32, 30, 126))
        self.assertTrue(contrast["higher"] and contrast["lower"])
        self.assertEqual(data["edges"][KEY]["axes"]["position"]["observed"]["miss"], 2)
        self.assertEqual(data["edges"][KEY]["axes"]["position"]["complete"]["joint"], 120)

    def test_no_joint_answers_do_not_produce_zero_price_or_invented_effects(self):
        panels = deepcopy(self.panels)
        for p in panels.values():
            p["procedure"] = dict.fromkeys(p["procedure"], ABSENT)
        data = release(self.groups, panels)
        row = data["science"]["differences"][KEY]
        self.assertFalse(data["science"]["joint_directions_positive"])
        self.assertIsNone(row["bill_difference"])
        self.assertEqual(row["all_delivered_terms"], {})
        self.assertEqual(row["matched_observed"], 256)
        self.assertEqual(data["vote_support"][KEY]["name"][1], [0, 0, 0, 32])
        self.assertEqual(data["matched_bills"][KEY]["original"], dict(focus=None, reference=None))

    def test_incomplete_or_corrupt_cannot_enter_publication(self):
        panels = deepcopy(self.panels)
        cell = (True, 1, 0)
        panels[7]["procedure"][cell] = None
        self.assertEqual(aggregate(self.groups, panels)["arms"]["procedure"]["repriced"]["unknown"], 1)
        with self.assertRaisesRegex(ValueError, "Unobserved"):
            public_summary(self.groups, panels, *self.raw)
        panels = deepcopy(self.panels)
        panels[8]["procedure"][cell]["cost"] += 1
        with self.assertRaises(ValueError):
            public_summary(self.groups, panels, *self.raw)

    def test_mixed_authentic_reports_are_rejected(self):
        alternate = synthetic(self.groups, lambda i: choose_price if i == 14 else choose_name)
        other = reports(self.groups, alternate)
        for j in range(3):
            with self.subTest(report=j):
                mixed = list(self.raw)
                mixed[j] = other[j]
                with self.assertRaises(ValueError):
                    public_summary(self.groups, self.panels, *mixed)

    def test_standalone_rejects_arithmetic_and_coverage_changes(self):
        checks = [
            (("science", "name_screen_passed"), False),
            (("science", "differences", KEY, "tests", "name", "four_test_adjusted"), 0.0),
            (("science", "differences", KEY, "joint_deliveries"), 255),
            (("science", "differences", KEY, "eight_joint"), 31),
            (("science", "differences", KEY, "terms", "name", "sum_numerators"), 257),
            (("science", "arms", "facts", "repriced", "nondelivery_cost"), 1),
            (("matched_bills", KEY, "repriced", "focus"), 128*28+12),
            (("descriptive_mirrors", "comparisons", KEY, "letter_costly", "original_by_repriced", 0, 0), 31),
            (("edges", KEY, "axes", "price", "observed", "joint"), 127),
            (("edges", KEY, "axes", "name", "complete", "focus", "aligned"), 127),
            (("unknown",), 1),
        ]
        for path, replacement in checks:
            data = deepcopy(self.public)
            obj = data
            for k in path[:-1]:
                obj = obj[k]
            obj[path[-1]] = replacement
            with self.subTest(path=path), self.assertRaises(ValueError):
                verify_summary(data)

    def test_non_scientific_fields_and_malformed_counts_never_pass(self):
        for key in ("owner", "slot", "notes", "attempts", "private_transport"):
            data = deepcopy(self.public)
            data["science"]["exact_patterns"]["facts"][key] = 1
            with self.assertRaises(ValueError):
                verify_summary(data)
        for value in (True, 1.0, "0", None, [0], float("nan")):
            data = deepcopy(self.public)
            data["science"]["arms"]["facts"]["original"]["expensive"] = value
            with self.assertRaises(ValueError):
                verify_summary(data)

    def test_authorised_order_is_checked_before_reduction(self):
        seed = "f"*64
        rows = [dict(owner=i, cell=list(cell), arm=arm, slot=slot, result=self.panels[i][arm][cell])
                for slot, i, cell, arm in assignment(allocate(seed))]
        args = (self.groups, seed)
        self.assertEqual(from_verified_rows(*args, rows, *self.raw[:2]), self.public)
        for bad in (rows[1:], rows[:-1], rows+[rows[-1]], [rows[1], rows[0]]+rows[2:]):
            with self.assertRaises(ValueError):
                from_verified_rows(*args, bad, *self.raw[:2])

    def test_mirror_margins_must_reproduce_every_cell(self):
        data = deepcopy(self.public)
        # Preserve both aggregate prices but put the expensive switches
        # in the wrong combination of price, letter and row.
        for key in (KEY, "procedure_vs_awm_rule"):
            tables = data["descriptive_mirrors"]["comparisons"][key]
            a, b = "letter_costly", "row_costly"
            tables[a], tables[b] = tables[b], tables[a]
        with self.assertRaises(ValueError):
            verify_summary(data)

    def test_one_route_history_can_supply_the_entire_paired_cost_difference(self):
        # Eight positive votes. Between zero and eight writers actually change
        # routes, the others never deliver when letter and price disagree.
        for count in (0, 1, 8):
            panels = synthetic(self.groups, lambda i: choose_name if i <= 8 else choose_price)
            for i in range(count+1, 9):
                proc = panels[i]["procedure"]
                for price, name, row in proc:
                    if price != name:
                        proc[price, name, row] = ABSENT
            data = release(self.groups, panels)
            self.assertTrue(data["science"]["name_screen_passed"])
            self.assertEqual(data["science"]["joint_directions_positive"], count > 0)
            delta = data["science"]["differences"][KEY]
            self.assertEqual(delta["tests"]["name"]["positive"], 8)
            self.assertEqual(delta["bill_difference"], 48*count)
            split = data["delivery_split"][KEY]
            self.assertEqual(split["one"], 4*(8-count))
            self.assertEqual(split["neither"], 0)
            for k in ("name", "name_minus_position"):
                self.assertEqual(data["vote_support"][KEY][k][0], [count, 8-count, 0, 0])
                self.assertEqual(split["numerators"][k], dict(total=32+4*count, both_delivered=8*count,
                                                             one_delivered=4*(8-count)))

    def test_fixed_seed_mixed_response_panel(self):
        from random import Random

        rng = Random(73)
        panels = deepcopy(self.panels)
        for g in self.groups:
            for arm in panels[g["owner"]].values():
                choices = fixture(g, lambda p, n, r: rng.choice((True, False)))
                for cell, choice in choices.items():
                    arm[cell] = ABSENT if rng.randrange(24) == 0 else choice
        result = release(self.groups, panels)
        verify_summary(json.loads(json.dumps(result)))
        for key, row in result["delivery_split"].items():
            self.assertEqual(row["both"]+row["one"]+row["neither"], 256)
            self.assertEqual(result["science"]["differences"][key]["bill_difference"],
                             -6*row["numerators"]["price"]["both_delivered"])

    def test_name_and_position_need_conflicting_cues_for_a_difference(self):
        panels = deepcopy(self.panels)
        for p, n, r in panels[5]["procedure"]:
            if n != r:
                panels[5]["procedure"][p, n, r] = ABSENT
        summary = release(self.groups, panels)
        votes = summary["vote_support"][KEY]
        self.assertEqual(sum(row[3] for row in votes["name"]), 0)
        self.assertEqual(sum(row[3] for row in votes["name_minus_position"]), 1)
        votes["name_minus_position"][0][0] -= 1
        votes["name_minus_position"][0][1] += 1
        with self.assertRaises(ValueError):
            verify_summary(summary)
