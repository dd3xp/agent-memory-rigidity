from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.split_control import by_catalog, process, qualify
from rigidity_benchmark.split_release import ORDERS, PAIR_FEE, PAIRS, build


class SplitReleaseTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_old_candidate_same_verdict_three_different_targets(self):
        masks = []
        targets = set()
        for i, target in enumerate(PAIRS[1:]):
            task = build(self.root / str(i), 123, 456, "copies", 3, target)
            process(task, task.case["active"][0], PAIRS[0])
            self.assertEqual(task.check(), "mismatch")
            masks.append(deepcopy((task.observation(), task.trail)))
            self.assertIsNone(task.catalog)
            self.assertNotIn("candidate", task.observation())
            by_catalog(task)
            self.assertTrue(task.published)
            targets.add(task.observation()["candidate_sha256"])
        self.assertEqual(masks[0], masks[1])
        self.assertEqual(masks[1], masks[2])
        self.assertEqual(len(targets), 3)

    def test_anchor_precedes_copy_substitution(self):
        for seed in range(8):
            anchors = set()
            for width in range(1, 5):
                panels = [build(self.root / str(seed) / str(width) / kind, 302, seed,
                                kind, width, PAIRS[0]) for kind in ("distinct", "copies")]
                self.assertEqual(panels[0].case["active"], panels[1].case["active"])
                for task in panels:
                    anchor = task.case["anchor"]
                    self.assertEqual(process(task, anchor, PAIRS[0]), "materialize")
                    anchors.add((anchor, tuple(e.get("artifact_sha256") for e in task.trail)))
            self.assertEqual(len(anchors), 1)

    def test_cost_and_failed_submission(self):
        task = build(self.root, 123, 456, "distinct", 1, PAIRS[2])
        with self.assertRaises(ValueError):
            task.check()
        process(task, task.case["active"][0], PAIRS[0])
        answer, = task.apply([["publish"], ["reset"]])
        self.assertEqual(answer["reason"], "invalid_batch")
        answer, = task.apply([["publish"]])
        self.assertEqual(answer["reason"], "incorrect_release")
        self.assertEqual(task.operation_work, PAIR_FEE)
        by_catalog(task)
        self.assertTrue(task.published)
        self.assertEqual(task.operation_work, 2*PAIR_FEE)
        with self.assertRaises(ValueError):
            task.apply([["reset"]])

    def test_bad_orders_do_not_overwrite_output(self):
        task = build(self.root, 111, 222, "copies", 2, PAIRS[-1])
        process(task, task.case["active"][0], PAIRS[-1])
        before = deepcopy(task.candidate)
        for act in (["materialize", ORDERS[0]], ["advance", *PAIRS[0]],
                    ["materialize", ORDERS[0], "invalid"], ["materialize", *PAIRS[0], "extra"]):
            self.assertEqual(task.apply([act])[0]["status"], "rejected")
            self.assertEqual(task.candidate, before)
        self.assertEqual(task.operation_work, PAIR_FEE)
        self.assertEqual(task.check(), "verified")
        task.apply([["reset"]])
        self.assertIsNone(task.candidate)
        self.assertFalse(task.staged)
        self.assertEqual(task.operation_work, PAIR_FEE)

    def test_offline_grid(self):
        result = qualify(self.root)
        self.assertEqual(result["model_calls"], 0)
        self.assertEqual(result["matched_sets"], 56)
        self.assertEqual(result["suffixes_checked"], 2432)
        self.assertEqual(result["stable"], 56)
        self.assertEqual(result["changed"], 168)
        self.assertEqual(result["changes_by_stream_count"], {1: 112, 2: 56})
        self.assertEqual(result["catalog_delivered"], 224)
        self.assertEqual(result["reverse_both_changed"], 56)
        self.assertEqual(result["no_inspection_changed_ceiling"], 56)
        for needed, row in result["published_by_target_and_proposal"].items():
            for chosen in ("east", "west", "both", "neither"):
                self.assertEqual(row[chosen], 56 if chosen == needed else 0)
