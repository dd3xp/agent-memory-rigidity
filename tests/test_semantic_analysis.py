"""Scoring and public reconstruction must preserve failures and semantic states."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.semantic_analysis import derive, reconstruct
from rigidity_benchmark.semantic_design import prepare, open_design
from rigidity_benchmark.semantic_study import run, public_report, scripted_adapter


class SemanticAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.root = Path(cls.temp.name)/"scripted"
        cls.plan = prepare(cls.root)
        cls.design, _ = open_design(cls.root)
        report, audit = run(cls.root, scripted_adapter, scripted=True)
        cls.report = public_report(report, audit)
        cls.rows = reconstruct(cls.report, cls.plan, cls.design)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_public_action_reconstruction_matches_all_192_assignments(self):
        self.assertEqual(len(self.rows), 192)
        self.assertTrue(all(r["exact"] for r in self.rows))
        self.assertTrue(all(r["future_regret_work"] == 0 for r in self.rows))

    def test_zero_effect_keeps_all_eight_histories_and_64_cost_pairs(self):
        result, pairs, histories = derive(self.rows)
        primary = result["primary"]["procedural_note-facts"]["estimate"]
        self.assertEqual(primary["histories"], 8)
        self.assertEqual(primary["mean"], 0)
        self.assertEqual(primary["history_percentiles_95"], [0, 0])
        self.assertEqual(result["paired"]["procedural_note-facts"]["joint_exact"], 64)

    def test_failure_is_in_delivery_endpoint_and_never_a_cost_saving(self):
        rows = deepcopy(self.rows)
        chosen = next(r for r in rows if (r["cohort"],r["world"],r["openness"],r["arm"]) ==
                      (1,"changed",1,"procedural_note"))
        chosen.update(exact=False,status="invalid_response",charged_work=0,
                      future_regret_work=None)
        result, _, _ = derive(rows)
        primary = result["primary"]["procedural_note-facts"]["estimate"]
        self.assertEqual(primary["histories"], 8)
        self.assertEqual(primary["mean"], -1/32)
        pair = result["paired"]["procedural_note-facts"]
        self.assertEqual(pair["joint_exact"], 63)
        self.assertEqual(pair["cheaper"], 0)
        self.assertEqual(pair["total_extra_work"], 0)

    def test_altered_actual_charge_is_rejected(self):
        changed = deepcopy(self.report)
        changed["episodes"][0]["result"]["trace"][-1]["state"]["operation_work"] += 1
        with self.assertRaises(ValueError):
            reconstruct(changed, self.plan, self.design)

    def test_informed_minimum_requires_actual_semantic_state(self):
        changed = deepcopy(self.report)
        row = changed["episodes"][0]
        known = next(s for s in row["states"] if s["catalog_known"])
        known["minimum"]["additional_work"] -= 1
        with self.assertRaises(ValueError):
            reconstruct(changed, self.plan, self.design)


if __name__ == "__main__":
    unittest.main()
