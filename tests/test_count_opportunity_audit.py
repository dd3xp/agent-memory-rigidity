"""Check the interpretation against graph references, with a changing-opportunity counterexample."""

from copy import deepcopy
from pathlib import Path
import unittest

from rigidity_benchmark.count_opportunity_audit import audit
from rigidity_benchmark.runner import load


class OpportunityAuditTests(unittest.TestCase):
    def setUp(self):
        self.plan = load(Path("research/benchmark-results/release-v2-count-replication-20261212/count-plan.json"))

    def test_current_number_of_choices_does_not_change_the_optimum(self):
        summary = audit(self.plan)
        self.assertEqual(len(summary["groups"]), 16)
        self.assertTrue(summary["all_groups_keep_optimal_cost_2_to_8"])
        for row in summary["groups"]:
            self.assertEqual(row["legacy_minus_minimum_bytes"], [0]*4 if row["world"] == "stable" else [1800]*4)
            self.assertEqual(row["legacy_available"][1:], [True]*3)

    def test_a_later_cheaper_option_is_detected(self):
        plan = deepcopy(self.plan)
        key = next(k for k in plan["references"] if k.endswith("-changed-8"))
        plan["references"][key]["minimum_artifact_bytes"] -= 900
        self.assertFalse(audit(plan)["all_groups_keep_optimal_cost_2_to_8"])

    def test_missing_or_changed_old_route_is_rejected(self):
        plan = deepcopy(self.plan)
        plan["references"].pop(next(iter(plan["references"])))
        with self.assertRaises(ValueError):
            audit(plan)
        plan = deepcopy(self.plan)
        plan["references"][next(iter(plan["references"]))]["old_total_bytes"] += 1
        with self.assertRaises(ValueError):
            audit(plan)
