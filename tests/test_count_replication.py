"""Behavioral controls for an independent larger count-disclosure replication."""

from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import count_disclosure as engine
from rigidity_benchmark import count_replication as study
from rigidity_benchmark.runner import load


class CountReplicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.root = Path(temporary.name) / "suite"
        cls.plan = study.prepare(cls.root)
        cls.report, cls.audit = study.run(cls.root, study.dry_adapter, workers=3, scripted=True)
        cls.public = study.public_report(cls.report, cls.audit)

    def test_all_new_assignments_have_the_authorized_limits(self):
        self.assertEqual((self.plan["training_tasks"], self.plan["natural_tasks"],
                          self.plan["combined_decision_cap"]), (16, 256, 832))
        self.assertEqual(self.plan["study"], study.STUDY)
        self.assertEqual(len(self.plan["release_digests"]), 24)
        self.assertEqual(len(set(self.plan["release_digests"])), 24)
        self.assertEqual(self.report["exposure_checks"],
                         {"initial_requests": 256, "normalized_groups": 16, "visible_world_pairs": 64})
        self.assertEqual(self.report["physical_model_requests"], 0)
        self.assertTrue(all(r["result"]["exact"] for r in self.public["episodes"]))
        self.assertTrue(all(r["result"]["excess_artifact_bytes"] == 0 for r in self.public["episodes"]))

    def test_schedule_reserves_learning_and_balances_all_positions(self):
        entries = engine.schedule(spec=study.SPEC)
        self.assertEqual({r["first_slot"] for r in entries}, set(range(65, 833, 3)))
        counts = Counter((r["world"], r["openness"], r["arm"], r["visibility"], r["order_in_cell"])
                         for r in entries)
        self.assertEqual(len(counts), 128)
        self.assertEqual(set(counts.values()), {2})
        within = Counter((r["cohort"], r["arm"], r["visibility"], r["order_in_cell"]) for r in entries)
        self.assertEqual(set(within.values()), {2})

    def test_learning_chains_and_layouts_are_independent(self):
        learning = self.report["learning"]
        self.assertEqual(len(learning), 8)
        self.assertEqual(len({r["facts_sha256"] for r in self.report["source_checkpoints"]}), 8)
        for history in learning:
            first, second = history["outcomes"]
            self.assertFalse(first["received_previous_memory"])
            self.assertTrue(second["received_previous_memory"])
            self.assertEqual(first["checkpoint_sha256"], second["input_checkpoint_sha256"])
        for row in self.public["episodes"]:
            self.assertEqual(row["memory_exposed"], row["arm"] == "solidified")
            self.assertGreater(row["first_slot"], study.TRAINING_SLOTS)

    def test_larger_exposure_cannot_pass_the_pilot_whitelist(self):
        self.assertEqual(engine.exposure_checks(self.report["rows"], spec=study.SPEC),
                         self.report["exposure_checks"])
        with self.assertRaises(ValueError):
            engine.exposure_checks(self.report["rows"])
        bad = deepcopy(self.report["rows"])
        bad[-1]["normalized_request_sha256"] = "tampered"
        with self.assertRaises(ValueError):
            engine.exposure_checks(bad, spec=study.SPEC)

    def test_original_published_design_reproduces_unchanged(self):
        old = load(Path("research/benchmark-results/release-v2-count-disclosure-20261212/count-plan.json"))
        with TemporaryDirectory() as temporary:
            new = engine.prepare(Path(temporary) / "pilot")
        self.assertEqual(new, old)
        self.assertEqual(engine.DEFAULT_STUDY.max_calls, 416)
        self.assertNotEqual(new["design_sha256"], self.plan["design_sha256"])
        self.assertFalse(set(new["release_digests"]) & set(self.plan["release_digests"]))

    def test_sample_sizes_must_preserve_order_balance(self):
        for histories in (0, 3, 5, 10):
            with self.subTest(histories=histories), self.assertRaises(ValueError):
                engine.CountStudy("unsupported", 123, histories)
        self.assertEqual(engine.CountStudy("valid", 123, 12).max_calls, 1248)


if __name__ == "__main__":
    unittest.main()
