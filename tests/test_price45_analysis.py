from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import json

from rigidity_benchmark.price44_request import execute_plan
from rigidity_benchmark.price45_analysis import accounting, analyze, audit, margins
from rigidity_benchmark.price45_design import STUDY, blocks, ledger, optimize
from rigidity_benchmark.price45_trial import execute, scripted, summarize
from rigidity_benchmark.rollup43_check import fixture


class ReplicationAnalysis(TestCase):
    @classmethod
    def setUpClass(cls):
        base = Path(__file__).resolve().parents[1]/"research"/"benchmark-results"/STUDY
        cls.plan = json.loads((base/"plan.json").read_bytes())
        cls.groups = {g["owner"]: g for g in cls.plan["schedule"]}
        cls.bank = blocks()
        with TemporaryDirectory() as tmp:
            cls.report, cls.calls = execute(Path(tmp), cls.plan, scripted, workers=2)

    def test_independent_audit_and_margin_schema(self):
        stats = analyze(self.plan, self.report)
        self.assertEqual(stats["checks"], dict(plans=13824, matched=96, checked=True))
        self.assertTrue(stats["replication_met"])
        self.assertEqual(stats["total"]["both_deliver"], 96)
        self.assertEqual({s["primary"]["old_delta"] for s in stats["omit_one"]}, {15})
        rows = margins(summarize(self.plan, self.report)["pairs"])
        self.assertEqual(list(map(len, rows.values())), [4, 16, 3, 4])
        self.assertEqual(rows["joint-choices"][0]["best"], 18)
        self.assertEqual([r["joint_excess_difference"] for r in rows["outcomes"]], [0, 0, 0, 216])
        for group in rows.values():
            for cell in group:
                self.assertTrue({"owner", "response_id", "slot", "note", "usage", "plan"}.isdisjoint(cell))

    def test_signed_old_choice_is_not_always_an_economic_loss(self):
        data = deepcopy(self.report)
        for row in data["rows"]:
            if row["arm"] == "off" and row["changed"]:
                g = self.groups[row["owner"]]
                spec = ledger(self.bank[g["owner"]-1], g, item=row)
                row["outcome"] = execute_plan(spec, None, "blocked")
        stats = analyze(self.plan, data)
        self.assertEqual(stats["registered"]["net"], 18)
        self.assertEqual(stats["primary"]["both_deliver"], 0)
        self.assertIsNone(stats["primary"]["mean_joint_excess_delta"])
        self.assertEqual(stats["components"]["overall"]["old_vs_failed"], 18)

    def test_threshold_includes_ties(self):
        for keep in (0, 5, 6):
            data, total = deepcopy(self.report), 0
            for row in data["rows"]:
                if (row["arm"] == "note" and row["ledger"] == "growing" and
                        row["width"] > 1 and row["changed"]):
                    total += 1
                    if total > keep:
                        g = self.groups[row["owner"]]
                        spec = ledger(self.bank[g["owner"]-1], g, item=row)
                        row["outcome"] = execute_plan(spec, optimize(spec)[1], "submitted")
            stats = analyze(self.plan, data)
            self.assertEqual(stats["registered"]["scenes"], 18)
            self.assertEqual(stats["registered"]["net"], keep)
            self.assertEqual(stats["replication_met"], keep >= 6)

    def test_tamper_detection(self):
        for k, value in (("primary", 8), ("scene", 0), ("minimum", 0), ("excess_delta", 27)):
            score = summarize(self.plan, self.report)
            score["pairs"][0][k] = value
            with self.assertRaises(ValueError):
                audit(self.plan, self.report, score)
        score = summarize(self.plan, self.report)
        score["registered"]["two_sided_p"] = 1
        with self.assertRaises(ValueError):
            audit(self.plan, self.report, score)

    def test_unreported_failure_and_no_duplicate_cost(self):
        calls = deepcopy(self.calls)
        calls[-1]["physical_attempts"].insert(0, dict(status="transient", usage={}))
        stats = accounting(self.plan, self.report, calls)["all"]
        self.assertEqual(stats["usage"]["physical_requests"], 211)
        self.assertEqual(stats["retry_attempts_only"]["unknown"]["output_tokens"], 1)
        with self.assertRaises(ValueError):
            accounting(self.plan, self.report, calls[:-1])
        with self.assertRaises(ValueError):
            accounting(self.plan, self.report, list(reversed(calls)))

    def test_all_historical_notes_disqualified(self):
        def no_note(req):
            return fixture(req, "save_workflow", dict(workflow="")) if req.memory else scripted(req)
        with TemporaryDirectory() as tmp:
            data, calls = execute(Path(tmp), self.plan, no_note)
        stats = analyze(self.plan, data)
        self.assertIsNone(stats["replication_met"])
        self.assertIsNone(stats["registered"])
        self.assertEqual(stats["checks"]["plans"], 1536)
        self.assertEqual(accounting(self.plan, data, calls)["all"]["usage"]["decisions"], 18)
