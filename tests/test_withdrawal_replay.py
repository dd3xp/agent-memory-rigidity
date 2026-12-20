"""Check public-only reconstruction of complete and fallback policy paths."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.persistence_replay import project_ledger, projection
from rigidity_benchmark.withdrawal_design import open_design, prepare
from rigidity_benchmark.withdrawal_policy import summarize
from rigidity_benchmark.withdrawal_replay import reconstruct
from rigidity_benchmark.withdrawal_trial import run
if __package__:
    from .test_withdrawal_trial import fallback, maximum_adapter, scripted_adapter
else:
    from test_withdrawal_trial import fallback, maximum_adapter, scripted_adapter


class WithdrawalReplayTests(unittest.TestCase):
    def example(self, adapter):
        with TemporaryDirectory() as d:
            root = Path(d)/"trial"
            prepare(root)
            report, calls = run(root, adapter, scripted=True)
            design, plan = open_design(root)
        public = projection(report)
        for history in public["histories"]:
            self.assertNotIn("memory", history)
            self.assertNotIn("facts", history)
        return (public, design, plan, project_ledger(calls)), summarize(report["episodes"])

    def test_offline_reconstruction(self):
        for adapter in (maximum_adapter, fallback, scripted_adapter):
            with self.subTest(adapter=adapter.__name__):
                args, expected = self.example(adapter)
                self.assertEqual(reconstruct(*args), expected)

    def test_misassigned_command_order_cost_or_plan_fails(self):
        (public, design, plan, calls), _ = self.example(maximum_adapter)
        for edit in ("status", "gate", "pay", "ownership", "exposure", "order"):
            with self.subTest(edit=edit):
                trial = deepcopy(public)
                ledger = list(calls)
                e = trial["episodes"][0]
                note = e["branches"]["note"]
                if edit == "status":
                    note["second"]["result"]["trace"][0]["status"] = "published"
                elif edit == "gate":
                    e["inspection"]["reason"] = "no_note"
                elif edit == "pay":
                    note["finals"]["withdraw"]["result"]["additional_work"] += 256
                elif edit == "ownership":
                    ledger[-1] = ledger[-1] | {"block": 999}
                elif edit == "exposure":
                    e["inspection"]["payloads"]["bare"] = e["inspection"]["payloads"]["note"]
                else:
                    e["recovery"]["order"].reverse()
                with self.assertRaises(ValueError):
                    reconstruct(trial, design, plan, ledger)
