"""Check sign, history weighting, missingness and charge accounting."""

from itertools import product
import unittest

from rigidity_benchmark import count_analysis as analysis


def grid():
    return [dict(cohort=h, world=w, openness=k, visibility=v, early_attempt=0)
            for h, w, k, v in product(analysis.HISTORIES, analysis.WORLD_STATES,
                                      analysis.OPENNESS, analysis.VISIBILITY)]


class CountAnalysisTests(unittest.TestCase):
    def test_prespecified_interaction_uses_both_worlds(self):
        data = grid()
        for row in data:
            h = row["cohort"]
            if row["visibility"] == "count_only" and row["openness"] == 8 and h == 1:
                row["early_attempt"] = 1
            if row["visibility"] == "count_only" and row["openness"] == 2 and h == 2:
                row["early_attempt"] = int(row["world"] == "changed")
            if row["visibility"] == "hidden" and row["openness"] == 2 and h == 3:
                row["early_attempt"] = 1
        result = analysis.contrast(data, "early_attempt")
        self.assertEqual([r["eight_minus_two"] for r in result["by_history"]], [1, -.5, 1, 0])
        estimate = result["estimates"]["eight_minus_two"]
        self.assertEqual(estimate["mean"], .375)
        self.assertEqual(estimate["ordered_resamples"], 256)

    def test_no_imputation_of_missing_outcome(self):
        data = grid()
        for row in data:
            if row["cohort"] == 1 and row["openness"] == 8 and row["world"] == "stable":
                row["early_attempt"] = None
        result = analysis.contrast(data, "early_attempt")
        self.assertIsNone(result["by_history"][0]["eight_minus_two"])
        self.assertEqual(result["estimates"]["interaction_2"]["histories"], 4)
        self.assertEqual(result["estimates"]["eight_minus_two"]["histories"], 3)
        self.assertIsNone(analysis.uncertainty([None])["mean"])
        self.assertIsNone(analysis.uncertainty([0])["history_percentiles_95"])

    def test_rejection_is_an_attempt_and_failed_release_is_no_saving(self):
        a = dict.fromkeys(analysis.BEHAVIOR, False) | dict(
            cohort=1, layout="layout", world="changed", openness=1, facts_sha256="facts", catalog_sha256="control",
            minimum_artifact_bytes=350, memory_exposed=False, observed=True, status="published", exact=True, workspace="snapshot",
            artifact_bytes=350, catalog_bytes=768, total_read_bytes=1118, first_slot=1)
        b = a | dict(early_attempt=True, early_unavailable=True, first_slot=4,
                     exact=False, status="turn_budget", workspace=None, artifact_bytes=0, total_read_bytes=768)
        pair = analysis.pair(a, b)
        self.assertEqual(pair["early_attempt"], 1)
        self.assertEqual(pair["early_paid"], 0)
        self.assertIsNone(pair["total_read_bytes"])
        self.assertEqual(analysis.counts([a, b])["failure_cost"], 768)
        self.assertIsNone(analysis.pair(a, b | {"observed": False})["early_attempt"])
        with self.assertRaises(ValueError):
            analysis.pair(a, b | {"catalog_sha256": "different"})

    def test_change_sign_is_target_minus_reference(self):
        data = grid()
        for row in data:
            row["early_attempt"] = int(row["visibility"] == "hidden" and row["openness"] == 8)
        result = analysis.contrast(data, "early_attempt")
        self.assertEqual(result["estimates"]["eight_minus_two"]["mean"], -1)
