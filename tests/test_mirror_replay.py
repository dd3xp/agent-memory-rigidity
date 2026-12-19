"""Recompute a complete public mirror fixture offline and reject label or boundary changes."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.mirror_analysis import analyze, export
from rigidity_benchmark.mirror_design import open_design, prepare
from rigidity_benchmark.mirror_replay import project_ledger, projection, reconstruct
from rigidity_benchmark.mirror_trial import run
from rigidity_benchmark.runner import save
if __package__:
    from .test_mirror import use_own_order
else:
    from test_mirror import use_own_order


class MirrorReleaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        storage = TemporaryDirectory()
        cls.addClassCleanup(storage.cleanup)
        cls.root = Path(storage.name)
        suite = cls.root/"suite"
        prepare(suite)
        cls.graphs, cls.plan = open_design(suite)
        report, audit = run(suite, use_own_order, scripted=True)
        cls.safe = projection(report)
        cls.ledger = project_ledger(audit)
        for name, obj in [("result", cls.safe), ("graphs", cls.graphs), ("cross-plan", cls.plan),
                          ("model-decisions", cls.ledger)]:
            save(cls.root/(name+".json"), obj)

    def test_actual_decisions_and_repairs(self):
        result = export(self.root, self.root/"out")
        self.assertEqual(result["primary"]["quartets"], 32)
        self.assertEqual(result["primary"]["blocks"], 8)
        self.assertTrue(result["descriptive_patterns"]["bidirectional_delivery"])
        self.assertTrue(result["descriptive_patterns"]["bidirectional_error"])
        self.assertFalse(result["descriptive_patterns"]["upper_lower_decline"]["AB_BA"])
        self.assertEqual(result["secondary"]["exact"]["block_mean"]["interaction"], 0)
        self.assertEqual(result["work"]["procedure"] - result["work"]["facts"], 64*256)
        self.assertEqual(result["matched_paths"]["BA"]["procedure"]["direct_repairs"], 32)
        self.assertEqual(result["physical"], 0)
        self.assertNotIn("memory", self.safe["histories"][0])
        self.assertNotIn("facts", self.safe["histories"][0])
        self.assertNotIn("Reuse the first successful order.", (self.root/"result.json").read_text("utf8"))

    def test_missing_acquisition_is_only_a_sensitivity_exclusion(self):
        report = deepcopy(self.safe)
        report["histories"][0]["write"]["accepted"] = False
        summary, _ = analyze(report, self.graphs)
        self.assertEqual(summary["primary"]["blocks"], 8)
        self.assertEqual(summary["acquired_subset"]["immediate"]["blocks"], 7)
        self.assertNotIn("sharp_null", summary["acquired_subset"]["immediate"])

    def test_reject_learning_direction_swap(self):
        altered = deepcopy(self.safe)
        h = altered["histories"][0]
        h["learned"] = "A" if h["learned"] == "B" else "B"
        with self.assertRaisesRegex(ValueError, "learned rule"):
            reconstruct(altered, self.graphs, self.plan, self.ledger)

    def test_reject_shifting_last_attempt_into_intervention(self):
        altered = deepcopy(self.safe)
        case = next(e for e in altered["episodes"] if e["cell"] == "BA")
        case["continuations"]["procedure"]["second_end"] += 2
        with self.assertRaises(ValueError):
            reconstruct(altered, self.graphs, self.plan, self.ledger)
