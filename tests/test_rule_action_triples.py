"""Aggregate agreement can hide which three responses belong to the same job."""

from copy import deepcopy
from fractions import Fraction
from itertools import product
import json
from pathlib import Path
from unittest import TestCase

from rigidity_benchmark import openness47_design as h
from rigidity_benchmark.price44_request import execute_plan
from rigidity_benchmark.rule_action_triples import CELLS, FRAME, ROLES, analyze, layout, roles
from rigidity_benchmark.rule_actions import practice
from rigidity_benchmark.rule_triple_checks import _action, allocation_check, build, pair_margins, qualify


class SameJobTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.aligned = build(1)
        cls.separate = build(0)

    def test_every_pair_table_and_registered_direction_can_agree(self):
        a, b = self.separate, self.aligned
        self.assertEqual(pair_margins(a), pair_margins(b))
        self.assertEqual(sum(pair_margins(b).values()), 8*8*21)
        x, y = analyze(a), analyze(b)
        self.assertEqual(x["contrasts"], y["contrasts"])
        for result in (x, y):
            row = result["multi"]
            self.assertEqual([row[k] for k in ("direction", "dear_bill", "opt_to_dear")], [16, 128, 8])
            self.assertEqual(result["tests"]["tails"]["direction"]["right"], "1/256")
            self.assertEqual(set(v["jobs"] for v in result["by_condition"].values()), {8})
        self.assertEqual((x["multi"]["only_dear"], y["multi"]["only_dear"]), (0, 8))
        self.assertEqual((x["tests"]["largest_tail"], y["tests"]["largest_tail"]), ("1", "1/256"))
        self.assertFalse(x["same_job_screen"])
        self.assertTrue(y["same_job_screen"])

    def test_uniform_draw_per_history_swaps_the_same_two_roles_across_prices(self):
        group = self.aligned[0][0]
        self.assertEqual(allocation_check(group), 8*3*3)
        frames = dict.fromkeys(CELLS, FRAME)
        orders = layout(group, frames, ROLES)
        self.assertEqual(orders[2, False][:3], ("action_B", "action_A", "facts"))
        self.assertEqual(orders[2, True][:3], ("action_A", "action_B", "facts"))
        with self.assertRaises(ValueError):
            layout(group, frames, ("dear", "dear", "facts"))
        with self.assertRaises(ValueError):
            layout(group, {**frames, (2, True): FRAME[:-1]}, ROLES)

    def test_reverse_witnesses_are_part_of_the_tails(self):
        sample = deepcopy(self.aligned)
        # Exchange the costly card with the facts for one entire history.
        group, _, _, cells = sample[0]
        for (w, flip), cell in cells.items():
            job = h.task(group, item=dict(width=w, changed=flip))
            k = roles(group, job)["dear"]
            cell["facts"], cell[k] = cell[k], cell["facts"]
        result = analyze(sample)
        witness = result["tests"]["tails"]["versus_facts"]
        self.assertEqual((result["multi"]["only_facts"], witness["net"]), (1, 6))
        brute = sum(sum(signs) >= 6 for signs in product((-1, 1), repeat=8))
        self.assertEqual(Fraction(witness["right"]), Fraction(brute, 256))
        self.assertEqual(witness["right"], "9/256")

    def test_terminal_no_action_is_not_an_optimum_or_unknown(self):
        sample = deepcopy(self.aligned)
        for group, _, _, cells in sample:
            for (w, flip), cell in cells.items():
                if w > 1:
                    job = h.task(group, item=dict(width=w, changed=flip))
                    cell["facts"] = execute_plan(job, None, "invalid")
        result = analyze(sample)
        self.assertEqual(result["multi"]["jobs"], 48)
        self.assertEqual(result["multi"]["all_delivered"], 0)
        self.assertEqual(result["multi"]["dear_joint"], 0)
        self.assertEqual(result["multi"]["only_dear"], 0)
        self.assertFalse(result["same_job_screen"])
        sample[0][3][8, True]["facts"] = None
        with self.assertRaises(ValueError):
            analyze(sample)

    def test_pure_benefit_has_direction_but_no_harm(self):
        sample = deepcopy(self.aligned)
        for group, _, _, cells in sample:
            for (w, flip), cell in cells.items():
                if w > 1:
                    job = h.task(group, item=dict(width=w, changed=flip))
                    arm = roles(group, job)
                    cell["facts"] = cell[arm["dear"]] = _action(job, 34)
                    cell[arm["cheap"]] = _action(job, 22)
        result = analyze(sample)
        self.assertEqual(result["multi"]["direction"], 48)
        self.assertEqual(result["multi"]["only_cheap_optimal"], 48)
        self.assertEqual(result["multi"]["dear_bill"], 0)
        self.assertFalse(result["same_job_screen"])

    def test_failed_acquisition_cannot_be_replaced_or_taken_as_evidence(self):
        sample = deepcopy(self.aligned)
        for i, (group, bits, old, cells) in enumerate(sample):
            a, b, c = bits
            job = practice(group, reverse_price=a, larger_a=b, first_b=c)[0]
            old[0] = execute_plan(job, None, "invalid")
            if i == 0:
                with self.assertRaises(ValueError):
                    analyze(sample)
            cells.clear()
            if i == 3:
                partial = analyze(sample)
                self.assertEqual(partial["eligible"], 4)
                self.assertEqual(partial["tests"]["largest_tail"], "1/16")
                self.assertFalse(partial["same_job_screen"])
        empty = analyze(sample)
        self.assertIsNone(empty["same_job_screen"])
        self.assertIsNone(empty["tests"])
        with self.assertRaises(ValueError):
            analyze(sample[1:])

    def test_rebuild_exhibit(self):
        root = Path(__file__).resolve().parents[1] / "research/benchmark-results/identification-controls"
        fixture = root / "paired-rule-actions/same-job-synthetic.json"
        self.assertEqual(qualify(), json.loads(fixture.read_bytes()))
