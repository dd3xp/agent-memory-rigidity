"""Isolation, parity and adverse outcomes in the preregistered replication."""
import ast
from copy import deepcopy
import inspect
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark import price44_check, price44_score, price44_trial
from rigidity_benchmark.price44_design import build as pilot
from rigidity_benchmark.price44_request import execute_plan
from rigidity_benchmark.price45_design import STUDY, anchor, blocks, ledger, optimize
from rigidity_benchmark.price45_trial import execute, qualify, scripted, summarize
from rigidity_benchmark.rollup43_check import fixture


class FrozenReplication(TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]/"research"/"benchmark-results"/STUDY
        cls.plan = json.loads((root/"plan.json").read_bytes())
        cls.bank = blocks()
        with TemporaryDirectory() as tmp:
            cls.report, cls.audit = execute(Path(tmp), cls.plan, scripted, workers=2)

    def test_frozen_engine(self):
        for old, new in ((price44_trial.execute, execute), (price44_score.summarize, summarize),
                         (price44_check.qualify, qualify)):
            self.assertEqual(ast.dump(ast.parse(inspect.getsource(old))),
                             ast.dump(ast.parse(inspect.getsource(new))))

    def test_prior_plan_rejected_before_any_action(self):
        with TemporaryDirectory() as tmp, self.assertRaises(ValueError):
            execute(Path(tmp), pilot(self.plan["draw"]), lambda _: self.fail("adapter ran"))
        other = dict(self.report, study="pilot")
        with self.assertRaises(ValueError):
            summarize(self.plan, other)

    def test_no_writer_replacement_or_undefined_loss(self):
        def empty_note(req):
            if req.memory:
                return fixture(req, "save_workflow", dict(workflow=""))
            return scripted(req)
        with TemporaryDirectory() as tmp:
            report, calls = execute(Path(tmp), self.plan, empty_note, workers=2)
        self.assertEqual(len(calls), 18)
        self.assertFalse(any(r["admitted"] for r in report["enrollment"]))
        self.assertEqual(summarize(self.plan, report), dict(registered=None, pairs=[]))

    def test_unknown_delivery_stops_without_resending(self):
        sent = []

        def ambiguous(req):
            sent.append(req.slot)
            raise RuntimeError("unobserved")
        with TemporaryDirectory() as tmp, self.assertRaisesRegex(RuntimeError, "unobserved"):
            execute(Path(tmp), self.plan, ambiguous, workers=1)
        self.assertEqual(sent, [self.plan["schedule"][0]["acquisition"][0]])

    def test_counterdirection_and_omitted_comparison(self):
        data = deepcopy(self.report)
        by_id = {g["owner"]: g for g in self.plan["schedule"]}
        for r in data["rows"]:
            g = by_id[r["owner"]]
            job = ledger(self.bank[r["owner"]-1], g, item=r)
            bits = optimize(job)[1] if r["arm"] == "note" else anchor(g)
            r["outcome"] = execute_plan(job, bits, "submitted")
        score = summarize(self.plan, data)
        self.assertEqual(score["registered"]["negative"], 18)
        self.assertEqual(sum(p["excess_delta"] for p in score["pairs"]), -216)
        for r in data["rows"]:
            if r["arm"] == "note":
                job = ledger(self.bank[r["owner"]-1], by_id[r["owner"]], item=r)
                r["outcome"] = execute_plan(job, None, "output_limit")
        score = summarize(self.plan, data)
        self.assertEqual(score["registered"]["net"], -18)
        self.assertTrue(all(p["excess_delta"] is None for p in score["pairs"]))

    def test_incomplete_or_reassigned_pair_rejected(self):
        for k in ("arm", "scene", "position"):
            data = deepcopy(self.report)
            data["rows"][0][k] = data["rows"][1][k] if k != "scene" else -1
            with self.assertRaises(ValueError):
                summarize(self.plan, data)
        with self.assertRaises(ValueError):
            summarize(self.plan, dict(self.report, rows=self.report["rows"][:-1]))

    def test_gates_and_all_opportunities(self):
        result = summarize(self.plan, self.report)
        self.assertEqual(len(self.audit), 210)
        self.assertEqual(result["registered"]["scenes"], 18)
        self.assertEqual(result["registered"]["positive"], 18)
        self.assertEqual(len(result["pairs"]), 96)
        self.assertEqual(sum(r["excess_delta"] for r in result["pairs"]), 216)
        self.assertEqual(sum(r["primary"] is None for r in result["pairs"]), 78)
