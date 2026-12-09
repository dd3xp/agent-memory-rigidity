"""Keep route cost comparisons paired by independent history."""

import unittest

from rigidity_benchmark.replication_analysis import behavior, openness_trends


class ReplicationAnalysisTests(unittest.TestCase):
    def test_only_paid_old_reads_before_a_catalog_count_as_commitment(self):
        old = {"status": "read", "workspace": "wide", "read_bytes": 14200}
        rejected = {"status": "rejected", "workspace": "wide", "read_bytes": 0}
        inspect = {"status": "catalog_inspected", "workspace": None, "read_bytes": 0}

        def observed(events, inspected):
            return behavior({"result": {"trace": events, "catalog_inspected": inspected,
                                        "inspection_before_artifact_attempt": events[0] == inspect}})

        self.assertTrue(observed([old, inspect], True)["late_inspection"])
        self.assertTrue(observed([old], False)["precommitment"])
        self.assertFalse(observed([old], False)["late_inspection"])
        self.assertFalse(observed([inspect, old], True)["precommitment"])
        self.assertFalse(observed([rejected, inspect], True)["precommitment"])

    def test_cost_levels_share_the_same_histories_when_a_release_is_inexact(self):
        cases = []
        for cohort, costs in enumerate(((0, 1800, 1800), (0, -768, 0), (6000, None, 9000)), 1):
            for openness, cost in zip((2, 4, 8), costs, strict=True):
                cases.append({"cohort": cohort, "openness": openness, "world": "changed",
                              "joint_exact": cost is not None, "total_bytes_saved": -cost if cost is not None else None,
                              "legacy_publish_effect": 0})
        trends = openness_trends(cases, 415)
        costs = trends["workflow_extra_bytes"]
        self.assertEqual(costs["common_eligible_histories"], [1, 2])
        self.assertEqual(trends["legacy_route_effect"]["common_eligible_histories"], [1, 2, 3])
        self.assertEqual([row["mean"] for row in costs["contrasts"]], [516, 384, 900])


if __name__ == "__main__":
    unittest.main()
