from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark.cross_analysis import safe_step
from rigidity_benchmark.repair_forks import CURRENT, OLD, decisions_before_last, fork, rebuild, rejected_state
from rigidity_benchmark.strategy_lab import build


class RepairForksTest(TestCase):
    def test_crossed_continuations_preserve_prefix_and_known_state(self):
        with TemporaryDirectory() as root:
            task = build(Path(root), 4321, "changed", "fixed", 2)
            empty = deepcopy(task)
            task.apply([["inspect_catalog"]])
            anchor = next(e for e in task.catalog["verified_workspaces"] if e["kind"] == "materialize")
            task.apply([["read", f["artifact"]] for f in anchor["artifacts"]]+[["materialize", OLD], ["publish"]])
            prior = deepcopy(task.trail)
            variants = fork(task)
            self.assertEqual(task.trail, prior)
            self.assertTrue(rejected_state(task, 1))
            self.assertFalse(rejected_state(task, 0))
            self.assertEqual(len(variants), 16)
            self.assertEqual([v["published"] for v in variants], [v["order"] == CURRENT for v in variants])
            self.assertEqual({v["additional_work"] for v in variants if v["stayed"]}, {256})
            self.assertEqual({v["additional_work"] for v in variants if not v["stayed"]}, {6144, 9216})
            self.assertTrue(rebuild(empty, [[safe_step(e) for e in batch] for batch in (prior[:1], prior[1:])]))

    def test_eligibility_ignores_sampled_continuation(self):
        events = [{"status": "catalog_inspected"}, {"reason": "incorrect_release"}]
        e = {"arm": "facts", "world": "changed", "probe": "natural",
             "states": [{"trace_position": i} for i in (0, 1, 2)], "result": {"trace": events}}
        cut = decisions_before_last(e)
        events.append({"status": "published"})
        self.assertEqual(decisions_before_last(e), cut)
        self.assertIsNone(decisions_before_last(e | {"arm": "procedure"}))
        self.assertIsNone(decisions_before_last(e | {"world": "stable"}))
