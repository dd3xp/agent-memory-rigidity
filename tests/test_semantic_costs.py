from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.analysis import usage_summary
from rigidity_benchmark.semantic_design import prepare
from rigidity_benchmark.semantic_study import run, scripted_adapter, public_report
from rigidity_benchmark.semantic_costs import derive, project


class SemanticCostTests(unittest.TestCase):
    def test_missing_tokens_and_failed_tasks_are_never_counted_as_savings(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)/"suite"
            prepare(root)
            report, audit = run(root, scripted_adapter, scripted=True)
        for c in audit:
            c["physical_attempts"] = [{"status": "completed", "receipt_sha256": "a"*64,
                "usage": {"input_tokens": 40, "output_tokens": 20, "reasoning_tokens": 10}}]
            c["response_id"] = "private-id"
        public = public_report(report, audit)
        public["physical_model_requests"] = len(audit)
        ledger = project(audit)
        self.assertTrue(all("response_id" not in c for c in ledger))
        data = derive(public, ledger)
        self.assertEqual(data["evaluation_by_arm"]["facts"]["gpt-6-luna"]["reported"]["input_tokens"], 5120)
        bad = deepcopy(ledger)
        bad[0]["model"] = "gpt-6-luna"
        with self.assertRaises(ValueError):
            derive(public, bad)
        bad = deepcopy(ledger)
        next(c for c in bad if c["phase"] == "evaluation")["request_sha256"] = "f"*64
        with self.assertRaises(ValueError):
            derive(public, bad)
        chosen = public["episodes"][0]
        chosen["result"]["exact"] = False
        for c in ledger:
            if c["phase"] == "evaluation" and c["first_slot"] == chosen["first_slot"]:
                c["physical_attempts"][0]["usage"]["reasoning_tokens"] = None
        public["usage"] = usage_summary(ledger)
        public["usage_by_phase"] = {p: usage_summary([c for c in ledger if c["phase"] == p])
                                   for p in ("learning", "memory", "evaluation")}
        data = derive(public, ledger)
        self.assertEqual(data["failed_task_usage"]["gpt-6-luna"]["decisions"], 2)
        self.assertTrue(all(all(v is None for v in p["token_difference"].values())
                            for p in data["joint_exact_pairs"] if not p["joint_exact"]))
