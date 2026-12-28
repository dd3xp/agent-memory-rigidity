from collections import Counter
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark import awm64_design as design
from rigidity_benchmark import awm64_trial as trial
from rigidity_benchmark.awm64_blocks import block_summary, primary_blocks, resampled_totals
from tests.test_awm64 import sample


class WriterBlocksTest(TestCase):
    def test_ordered_resamples_count_tied_values(self):
        values = [3, -2, 0, 0, 1]
        brute = Counter(sum(row) for row in product(values, repeat=len(values)))
        self.assertEqual(brute, resampled_totals(values))

    def test_equal_rate_different_concentration(self):
        concentrated = block_summary([3]*8 + [0]*24)
        diffuse = block_summary([1]*24 + [0]*8)
        self.assertEqual(concentrated["net"], diffuse["net"])
        self.assertEqual(concentrated["writers_to_erase_direction"], 8)
        self.assertEqual(diffuse["writers_to_erase_direction"], 24)
        self.assertLess(concentrated["empirical_middle_95"][0], diffuse["empirical_middle_95"][0])
        self.assertGreater(concentrated["empirical_middle_95"][1], diffuse["empirical_middle_95"][1])

    def test_reversals_ties_and_constant(self):
        for sign in (-1, 1):
            mixed = block_summary([sign*3, sign*2, -sign*2, -sign] + [0]*28)
            self.assertEqual(mixed["writers_to_erase_direction"], 1)
            self.assertFalse(mixed["constant"])
            self.assertEqual(mixed["omit_one_range"], [-1, 4] if sign == 1 else [-4, 1])
        tied = block_summary([-1, 1] * 16)
        self.assertEqual(tied["writers_to_erase_direction"], 0)
        self.assertFalse(tied["constant"])
        self.assertTrue(block_summary([0] * 32)["constant"])

    def test_scoring_agrees_on_all_assigned_and_absent_plans(self):
        groups = design.build("1"*64)["main31"]
        with TemporaryDirectory() as tmp:
            report = trial.lane_run(Path(tmp), "main31", groups, sample)
        original = primary_blocks(groups, report)
        for row in original.values():
            self.assertEqual(row["empirical_middle_95"], [96, 96])
            self.assertEqual((row["direct_bill_gap"], row["remaining_bill_gap"]), (1152, 0))
        missing = dict(plan=None, delivered=False, totals=None, charges={}, cost=0,
                       status="invalid", operations=0)
        for arm in ("procedure", "facts"):
            slot = next(r["slot"] for r in groups[0]["sequence"]
                        if r["arm"] == arm and r["changed"] and r["width"] == 2)
            item = next(r for r in report["rows"] if r["slot"] == slot)
            item["result"] = missing
        updated = primary_blocks(groups, report)
        self.assertEqual(updated["procedure"]["absent_plan_extremes"], [94, 96])
        self.assertEqual(updated["awm_lm"]["absent_plan_extremes"], [95, 96])
        self.assertEqual(updated["procedure"]["jointly_delivered"], 95)
        self.assertEqual(updated["awm_lm"]["direct_bill_gap"], 1140)
