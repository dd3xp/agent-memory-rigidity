"""Scripted local repairs and copies, without model traffic."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.competitive_design import instance
from rigidity_benchmark.persistence_replay import projection, project_ledger
from rigidity_benchmark.runner import load
from rigidity_benchmark.withdrawal_design import prepare
from rigidity_benchmark.withdrawal_trial import run
from rigidity_benchmark.withdrawal_witness import bundle, direct, evidence, fork
from rigidity_benchmark.semantic_design import RECIPE
if __package__:
    from .test_withdrawal_trial import maximum_adapter
else:
    from test_withdrawal_trial import maximum_adapter


class WitnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)/"study"
        prepare(cls.root)
        raw, calls = run(cls.root, maximum_adapter, scripted=True)
        cls.report, cls.ledger = projection(raw), project_ledger(calls)
        cls.graphs, cls.plan = load(cls.root/"design.json"), load(cls.root/"cross-plan.json")

    def test_distinguish_failed_submission_from_reads_only(self):
        data = evidence(self.report, self.graphs, self.plan, self.ledger)
        self.assertEqual(data["pairs"], 112)
        bad = data["groups"]["changed/rejected/wrong"]
        self.assertEqual(bad["second_order_edit"], 56)
        self.assertEqual(bad["withdraw"]["direct"], 56)
        self.assertEqual(bad["keep"]["same_cost_edit"], 56)
        self.assertEqual(data["groups"]["stable/other/none"]["local"], 56)
        self.assertTrue(all(r["minimum"]["additional_work"] in (0, 256) for r in data["witnesses"]))

    def test_correct_candidate_only_needs_publication(self):
        case = next(c for c in self.graphs["evaluation"] if c["level"] == 1)
        task = instance(self.root, case)
        w = case["anchor"]
        rule = RECIPE[case["contract"]]
        self.assertIsNone(direct(task, rule))
        task.apply([["read", w+"/0"], ["read", w+"/1"], ["materialize", rule]])
        self.assertEqual(direct(task, rule), [["publish"]])
        self.assertFalse(task.published)

    def test_bundle_identity_and_receipt_integrity(self):
        for p in ("copies", "distinct"):
            case = next(c for c in self.graphs["evaluation"] if c["panel"] == p and c["level"] == 4)
            task = instance(self.root, case)
            self.assertEqual(len({bundle(task, n) for n in task.families}), 1 if p == "copies" else 4)
            e = deepcopy(next(v for v in self.report["episodes"] if v["folder"] == case["folder"]))
            e["branches"]["note"]["second"]["result"]["trace"][0]["charged_bytes"] += 1
            with self.assertRaises(ValueError):
                fork(task, e)
