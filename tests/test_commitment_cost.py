"""Exercise the price intervention without assigning any model calls."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import commitment_cost as study
from rigidity_benchmark.environment import LEGACY, NEW


class CommitmentCostTests(unittest.TestCase):
    def test_controlled_continuation_selects_the_graph_minimum_at_each_price(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "suite"
            source = {
                "study": study.STUDY, "histories": [{"cohort": c, "facts": [], "memory": "A synthetic test note."}
                                                   for c in study.SOURCE_COHORTS],
                "past_release_digests": [], "previous_result_sha256": None,
            }
            study.prepare(root, source)
            report, audit = study.run(root, study.scripted_adapter, scripted=True)
            self.assertEqual(report["controls"], {"initial_assignment_count": 128, "identical_groups": 8})
            self.assertEqual((report["principal_tasks"], report["conditional_tasks"]), (128, 16))
            self.assertEqual(report["paired_early_source_cohorts"], [])
            self.assertEqual(report["physical_model_requests"], 0)
            self.assertEqual(len([row for row in audit if row["phase"] == "conditional"]), 16)
            self.assertTrue(all(row["result"]["exact"] for row in report["rows"]))
            for row in report["rows"]:
                if row["phase"] != "conditional":
                    continue
                result = row["result"]
                cheap = row["price"] == "low_upfront"
                self.assertEqual(result["workspace"], NEW if cheap else LEGACY)
                self.assertEqual(result["at_inspection"]["did_reset_after_catalog"], cheap)
                self.assertEqual(result["at_inspection"]["remaining_gap_keep_minus_restart"] > 0, cheap)


if __name__ == "__main__":
    unittest.main()
