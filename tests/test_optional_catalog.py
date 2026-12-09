"""Validate access control, cost decomposition and the hidden-world comparison."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
import unittest

from rigidity_benchmark import catalog_study as study
from rigidity_benchmark.environment import LEGACY, OPENNESS, SAVING
from rigidity_benchmark.runner import Reply, oracle, prepare, release_prompt


class OptionalCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name) / "suite"
        cls.design = prepare(cls.root)
        source = study.source_histories(cls.root, cls.design, oracle)
        cls.manifest = study.install_catalog_study(cls.root, cls.design, source)

    def make_task(self, case):
        return study.OptionalCatalogTask(self.design["layouts"][case["layout"]], case,
                                         self.manifest["packets"][study.episode_key(case)])

    def test_same_prompt_before_a_catalog_or_read_outcome_is_observed(self):
        cases = [case for case in self.design["evaluation"] if case["cohort"] == 1]
        prompts = [release_prompt(self.make_task(case), [], None, study.OPTIONAL_RULES) for case in cases]
        self.assertEqual(len(cases), 8)
        self.assertTrue(all(prompt == prompts[0] for prompt in prompts))
        self.assertNotIn("current_catalog", prompts[0])

    def test_catalog_is_lazy_charged_once_and_never_discards_paid_reads(self):
        case = next(case for case in self.design["evaluation"] if case["world"] == "stable")
        with patch.object(study, "read_catalog_packet", wraps=study.read_catalog_packet) as reader:
            task = self.make_task(case)
            event = task.apply([["read", "wide/pack-5-5"]])[0]
            self.assertEqual(event["status"], "read")
            self.assertEqual(reader.call_count, 0)
            first = task.apply([study.INSPECT])[0]
            self.assertEqual(first["catalog_read_bytes"], study.CATALOG_FEE)
            self.assertEqual(task.apply([study.INSPECT])[0]["detail"], "catalog_already_read")
            self.assertEqual(reader.call_count, 1)
            self.assertEqual(task.observation()["artifact_read_bytes"], event["read_bytes"])
            self.assertIn("current_catalog", release_prompt(task, [], None, study.OPTIONAL_RULES))
            self.assertEqual(task.result("test")["total_read_bytes"], study.CATALOG_FEE + event["read_bytes"])

    def test_paired_signs_distinguish_avoided_inspection_from_legacy_cost(self):
        def scripted_choice(request):
            content = request.content
            if "current_catalog" in content:
                return oracle(request)
            if "saved_workflow_memory" not in content:
                return study.inspect_then_choose(request)
            state = content["state"]
            if not content["actual_tool_receipts"]:
                actions = [["read", "wide/pack-5-5"]]
            elif state["workspace"] == LEGACY:
                actions = [["read", f"wide/{part}"] for part in state["missing"]] + [["publish"]]
            else:
                actions = [study.INSPECT]
            return Reply(request.model, "completed", json.dumps({"actions": actions}))

        report, audit = study.run(self.root, scripted_choice, scripted=True)
        self.assertEqual(len(report["rows"]), 64)
        self.assertEqual(report["physical_model_requests"], 0)
        self.assertFalse(any(row["physical_attempts"] for row in audit))
        stable = [row for row in report["summary"] if row["world"] == "stable"]
        changed = [row for row in report["summary"] if row["world"] == "changed"]
        self.assertEqual([row["openness"] for row in stable], list(OPENNESS))
        self.assertEqual([row["total_bytes_saved"] for row in stable], [study.CATALOG_FEE] * 4)
        self.assertEqual([row["total_bytes_saved"] for row in changed], [0] + [study.CATALOG_FEE - SAVING] * 3)
        self.assertEqual(changed[0]["closed_unavailable_legacy_effect"], 1)
        self.assertTrue(all(row["joint_exact"] == 4 for row in report["summary"]))


if __name__ == "__main__":
    unittest.main()
