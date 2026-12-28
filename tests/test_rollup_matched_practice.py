from copy import deepcopy
from itertools import product
import json
from pathlib import Path
from unittest import TestCase

from rigidity_benchmark import rollup_matched_practice as control
from rigidity_benchmark import openness47_design as base
from rigidity_benchmark.price44_request import execute_plan
from rigidity_benchmark.rollup_relabel import PANELS, signature


class MatchedPracticeTest(TestCase):
    def test_margins_from_visible_tables(self):
        self.assertEqual(len(set(control.layouts())), 4)
        for letters, positions in control.layouts():
            for pair in (letters, positions):
                self.assertEqual(control.cycles(pair[0]), (3, 4))
                self.assertEqual(control.matching_key(pair[0]), control.matching_key(pair[1]))
            for n, p in PANELS:
                layout = tuple(letters[n][positions[p].index(i)] for i in range(7))
                self.assertEqual(sum(i == j for i, j in enumerate(layout)), 1)
                # Cycle structure still differs across agreement versus conflict.
                self.assertEqual(control.cycles(layout), (1, 3, 3) if n == p else (1, 2, 4))

    def test_literal_copy_mapped_by_independent_executor(self):
        group = control.replica()["schedule"][0]
        original = deepcopy(group)
        for width, changed in product(base.WIDTHS, (True, False)):
            job = base.task(group, item=dict(width=width, changed=changed))
            for n, p in PANELS:
                history = control.practice(group, control.layouts()[0], n, p)
                for prior in history:
                    letter, row = control.copies(prior, job)
                    for direction, answer in ((n, letter), (p, row)):
                        result = execute_plan(job, answer, "submitted")
                        self.assertEqual(result["delivered"], width > 1 or direction == 0)
                        self.assertEqual(result["cost"], 22 if direction == changed else 34)
        self.assertEqual(group, original)

    def test_counterexample_needs_no_volume_or_history(self):
        group = control.replica()["schedule"][0]
        for changed in (True, False):
            rows = base.task(group, item=dict(width=2, changed=changed))["streams"]
            filtered = [{k: row[k] for k in ("amount", "prices", "stream")} for row in reversed(rows)]
            self.assertEqual(control.anchor_from_prices({"streams": filtered}),
                             base.display(base.A, group["names"]))

    def test_current_only_action_cancels_with_fixed_current_order(self):
        for answer in (-1, 0, 1):
            stats = signature(dict.fromkeys(PANELS, answer))
            self.assertEqual((stats["name"], stats["position"]), (0, 0))

    def test_memory_presence_shortcut_passes_forced_and_stable_checks(self):
        group = control.replica()["schedule"][0]
        for width, changed in product(base.WIDTHS, (True, False)):
            current = base.task(group, item=dict(width=width, changed=changed))
            actions = [control.presence_only(current, flag) for flag in (False, True)]
            plain, extra = [execute_plan(current, a, "submitted") for a in actions]
            self.assertTrue(plain["delivered"] and extra["delivered"])
            self.assertEqual(extra["cost"] - plain["cost"], 12 if changed and width > 1 else 0)

    def test_all_synthetic_checks_reproduce(self):
        output = control.qualify()
        folder = Path(__file__).resolve().parents[1] / "research/benchmark-results/identification-controls"
        self.assertEqual(output, json.loads((folder / "rollup-matched-practice/design-counts.json").read_bytes()))
        self.assertEqual(output["controls"]["blind_anchor_matches"], 256)
        self.assertEqual(output["old_plan_checks"], 131072)
        self.assertEqual(output["presence_only"],
                         dict(joint_delivery=256, forced_or_stable_identical=160,
                              repriced_multi_to_old=96, bill_gap=1152))
        for policy in output["policies"].values():
            self.assertEqual(policy["multi"], 3072)
            self.assertEqual(policy["bill"], 28 * 3072)
            self.assertEqual(policy["overpaid"], 1536)
