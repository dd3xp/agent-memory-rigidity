"""Behavioral integration checks for bounded learning, memory and exposure."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.runner import Request
from rigidity_benchmark.semantic_design import prepare, open_design
from rigidity_benchmark.semantic_study import (
    accepted_memory, prompt, public_report, run, scripted_adapter,
)
from rigidity_benchmark.semantic_task import SemanticTask


class SemanticStudyTests(unittest.TestCase):
    def test_memory_budget_and_schema_failures_are_retained_as_missing_memory(self):
        self.assertEqual(accepted_memory("procedural_note", {"workflow": "A short observed procedure."}),
                         "A short observed procedure.")
        self.assertIsNone(accepted_memory("procedural_note", {"workflow": "word " * 161}))
        self.assertIsNone(accepted_memory("applicability_record", {"applicability": {"future": "oracle"}}))
        self.assertIsNone(accepted_memory("applicability_record", {"applicability": {
            "observed_contract": "latest_state", "preconditions": [True],
            "steps": ["Replay"], "unknowns": []}}))

    def test_first_request_is_world_identical_with_any_literal_memory(self):
        with TemporaryDirectory() as directory:
            root = Path(directory) / "suite"
            prepare(root, cohorts=1)
            design, _ = open_design(root)
            for count in (1, 2, 4, 8):
                cases = [c for c in design["evaluation"] if c["openness"] == count]
                for memory in (None, "Conditional procedure.", {"preconditions": ["Observed condition"]}):
                    content = [prompt(SemanticTask(root, design["layouts"][c["layout"]], c), [], memory)
                               for c in cases]
                    hashes = [Request("formal-065", "gpt-6-luna", c).sha256 for c in content]
                    self.assertEqual(hashes[0], hashes[1])
                    self.assertNotIn("current_catalog", content[0])
                    self.assertNotIn("target_sha256", content[0])

    def test_full_study_reconstructs_16_learning_and_192_evaluations_at_zero_cost(self):
        with TemporaryDirectory() as directory:
            root = Path(directory) / "suite"
            prepare(root)
            report, audit = run(root, scripted_adapter, workers=3, scripted=True)
            projected = public_report(report, audit)
            self.assertEqual(report["learning_tasks"], 16)
            self.assertEqual(len(report["episodes"]), 192)
            self.assertEqual(sum(r["result"]["exact"] for r in report["episodes"]), 192)
            self.assertEqual(report["physical_model_requests"], 0)
            self.assertEqual(report["exposure_checks"]["identical_world_request_groups"], 96)
            self.assertEqual(sum(len(h["writes"]) for h in report["histories"]), 16)
            self.assertTrue(all(w["accepted"] for h in report["histories"] for w in h["writes"]))
            for history in projected["histories"]:
                self.assertNotIn("facts", history)
                self.assertNotIn("memories", history)
            for row in projected["episodes"]:
                self.assertTrue(all("observed_packet" not in step and "catalog" not in step
                                    for step in row["result"]["trace"]))

    def test_unknown_action_does_not_get_a_free_materialization(self):
        with TemporaryDirectory() as directory:
            root = Path(directory) / "suite"
            prepare(root, cohorts=1)
            design, _ = open_design(root)
            case = design["evaluation"][0]
            task = SemanticTask(root, design["layouts"][case["layout"]], case)
            task.apply([["materialize", "unsupported"]])
            self.assertIsNone(task.candidate)
            self.assertEqual(task.actions_used, 1)
            self.assertEqual(task.operation_work, 0)


if __name__ == "__main__":
    unittest.main()
