"""History-level alignment and cost screens with synthetic actions only."""

from copy import deepcopy
from unittest import TestCase

from rigidity_benchmark import openness47_design as h
from rigidity_benchmark.awm64_design import replica
from rigidity_benchmark.price44_request import execute_plan
from rigidity_benchmark.rollup_cue_score import _screen, aggregate
from tests.test_rollup_cues import fixture


def price(change, n, p):
    return change


def name(change, n, p):
    return n


class CueInferenceTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups = replica()["schedule"]
        cls.panels = {g["owner"]: dict(facts=fixture(g, price), procedure=fixture(g, name),
                                       awm_rule=fixture(g, price)) for g in cls.groups}

    def test_whole_history_is_the_unit(self):
        data = aggregate(self.groups, self.panels)
        self.assertTrue(data["name_screen_passed"] and data["joint_directions_positive"])
        self.assertEqual(data["exact_patterns"]["procedure"], {"letters": 32})
        pair = data["differences"]["procedure_vs_facts"]
        self.assertEqual(pair["bill_difference"], 32*48)
        self.assertEqual(pair["tests"]["name"]["positive"], 32)
        self.assertEqual(pair["tests"]["name"]["average"], 1)
        self.assertEqual(pair["tests"]["name"]["four_test_adjusted"], 8/2**32)
        self.assertEqual(pair["repriced_net_expensive"], 64)
        self.assertEqual(pair["joint_deliveries"], 256)

    def test_an_exemplar_which_also_follows_letters_blocks_specificity(self):
        panels = deepcopy(self.panels)
        for panel in panels.values():
            panel["awm_rule"] = panel["procedure"]
        result = aggregate(self.groups, panels)
        self.assertFalse(result["name_screen_passed"])
        tests = result["differences"]["procedure_vs_awm_rule"]["tests"]
        self.assertEqual(tests["name"]["tied"], 32)
        self.assertIsNone(tests["name"]["two_sided_sign"])

    def test_a_gap_is_distinct_from_an_observed_nondelivery(self):
        panels = deepcopy(self.panels)
        key = (False, 0, 0)
        panels[1]["procedure"][key] = None
        job = h.task(self.groups[1], item=dict(width=2, changed=False))
        panels[2]["procedure"][key] = execute_plan(job, None, "blocked")
        data = aggregate(self.groups, panels)
        self.assertFalse(data["name_screen_passed"])
        side = data["arms"]["procedure"]["original"]
        self.assertEqual((side["unknown"], side["nondelivery"], side["delivered"]), (1, 1, 126))
        pair = data["differences"]["procedure_vs_facts"]
        self.assertEqual((pair["observed"], pair["eight_joint"]), (31, 30))
        self.assertEqual(pair["original_joint"], 126)

    def test_identical_total_cost_does_not_identify_letter_following(self):
        panels = deepcopy(self.panels)
        for group in self.groups:
            panels[group["owner"]]["procedure"] = fixture(group, lambda c, n, p: p)
        data = aggregate(self.groups, panels)
        self.assertEqual(data["exact_patterns"]["procedure"], {"rows": 32})
        self.assertEqual(data["differences"]["procedure_vs_facts"]["bill_difference"], 32*48)
        self.assertFalse(data["name_screen_passed"])

    def test_reference_sensitivity_to_ties(self):
        self.assertFalse(_screen([8]*7+[0]*25, 32)["available_positive"])
        self.assertTrue(_screen([8]*8+[0]*24, 32)["available_positive"])
        self.assertFalse(_screen([8]*8+[-2]+[0]*23, 32)["available_positive"])
