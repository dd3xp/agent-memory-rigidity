from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.rollup43_design import build
from rigidity_benchmark.rollup43_check import scripted
from rigidity_benchmark.rollup43_trial import execute
from rigidity_benchmark.rollup43_public import project, restore
from rigidity_benchmark.rollup43_analysis import analyze


class PublicLedger(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = build(dict(seed="ab"*32, coins="01"*48))
        with TemporaryDirectory() as td:
            report, audit = execute(Path(td)/"synthetic", cls.plan, scripted)
        for i, c in enumerate(audit, 1):
            c.update(reported_effort=None, physical_attempts=[dict(
                status="completed", receipt_sha256=f"{i:064x}",
                usage=dict(input_tokens=8, output_tokens=4, reasoning_tokens=None))])
        cls.actions, cls.calls = project(cls.plan, report, audit)

    def test_synthetic_effect(self):
        report = restore(self.plan, self.actions, self.calls)
        stats, paired, bridge = analyze(self.plan, report, self.calls)
        self.assertEqual(len(paired), 96)
        self.assertEqual(stats["registered"]["positive"], 48)
        self.assertEqual(stats["changed"]["obsolete_on_loss"], 48)
        self.assertEqual(stats["stable"]["losses"], 0)
        self.assertEqual({x["changed"]["pairs"] for x in stats["omit_one"]}, {40})
        self.assertEqual(stats["costs"]["all"]["usage"]["unknown"]["reasoning_tokens"], 210)
        self.assertEqual(len(bridge["individual"]), 36)
        for x in bridge["totals"]:
            self.assertEqual(2*x["net"], x["credit_twice"]+x["choice_twice"])

    def test_absence_and_failed_attempt(self):
        actions, calls = deepcopy((self.actions, self.calls))
        actions["decisions"][0].update(status="blocked", plan=None)
        call = calls[18]
        call["status"] = call["physical_attempts"][0]["status"] = "blocked"
        call["physical_attempts"].insert(0, dict(status="http_429", receipt_sha256="e"*64,
            usage=dict(input_tokens=None, output_tokens=None, reasoning_tokens=None)))
        report = restore(self.plan, actions, calls)
        stats, _, _ = analyze(self.plan, report, calls)
        self.assertEqual(stats["costs"]["all"]["usage"]["physical_requests"], 211)
        self.assertEqual(stats["costs"]["all"]["retry_attempts_only"]["unknown"]["input_tokens"], 1)
        self.assertEqual(sum(stats[g][a]["absent"] for a in ("off", "note")
                             for g in ("stable", "changed")), 1)

    def test_no_admission(self):
        actions = deepcopy(self.actions)
        actions["decisions"] = []
        for row in actions["learning"]:
            row["valid_note"] = False
        report = restore(self.plan, actions, self.calls[:18])
        stats, _, _ = analyze(self.plan, report, self.calls[:18])
        self.assertIsNone(stats["registered"])
        self.assertFalse(stats["changed"]["pairs"])

    def test_fail_closed(self):
        for name in ("leak", "duplicate", "wrong_arm", "dropped", "note", "wrong_receipt"):
            actions, calls = deepcopy((self.actions, self.calls))
            if name == "leak":
                actions["learning"][0]["note"] = "private text"
            elif name == "duplicate":
                calls[-1]["physical_attempts"] = calls[-2]["physical_attempts"]
            elif name == "wrong_arm":
                actions["decisions"][:2] = actions["decisions"][:2][::-1]
            elif name == "dropped":
                actions["decisions"].pop()
            elif name == "note":
                actions["learning"][0]["valid_note"] = False
            else:
                calls[0]["status"] = "blocked"
            with self.subTest(name), self.assertRaises(ValueError):
                restore(self.plan, actions, calls)
