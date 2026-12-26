from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.price44_design import build
from rigidity_benchmark.price44_check import scripted
from rigidity_benchmark.price44_trial import execute
from rigidity_benchmark.price44_public import project, restore
from rigidity_benchmark.price44_analysis import analyze, derive
from rigidity_benchmark.price44_enumeration import check
from rigidity_benchmark.runner import save


class PublicPrices(unittest.TestCase):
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
        stats, paired, cross = analyze(self.plan, report, self.calls)
        self.assertEqual(len(paired), 96)
        self.assertEqual(len(cross), 48)
        self.assertEqual(stats["registered"]["positive"], 18)
        self.assertEqual(stats["primary"]["costly_note_old_vs_cheaper"], 18)
        self.assertEqual(stats["primary"]["mean_joint_excess_delta"], 12)
        self.assertEqual(stats["primary"]["note"]["operations"], 126)
        self.assertEqual(stats["single_reversed"]["note"]["delivered_excess"], 0)
        self.assertEqual(stats["single_reversed"]["note"]["price"], 30*34)
        self.assertEqual(stats["matched_open"]["difference"], 18)
        self.assertEqual(stats["matched_open"]["gain_then_loss"], 0)
        self.assertEqual({x["primary"]["pairs"] for x in stats["omit_one"]}, {15})
        self.assertEqual(stats["costs"]["all"]["usage"]["unknown"]["reasoning_tokens"], 210)

    def test_costly_choice_does_not_imply_joint_loss(self):
        actions = deepcopy(self.actions)
        report = restore(self.plan, actions, self.calls)
        _, pairs, _ = analyze(self.plan, report, self.calls)
        replace = {p["off"]["slot"] for p in pairs if p["primary"] is not None}
        for r in actions["decisions"]:
            if r["slot"] in replace:
                r["plan"] = "0000000"
        stats, _, _ = analyze(self.plan, restore(self.plan, actions, self.calls), self.calls)
        self.assertEqual(stats["primary"]["gains"], 18)
        self.assertEqual(stats["primary"]["old_delta"], 18)
        self.assertEqual(stats["primary"]["off"]["rejected"], 18)
        self.assertEqual(stats["primary"]["costly_note_old_vs_cheaper"], 0)
        self.assertIsNone(stats["primary"]["mean_joint_excess_delta"])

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

    def test_enumeration_and_broken_invoice(self):
        with TemporaryDirectory() as td:
            folder = Path(td)
            for name, data in (("plan", self.plan), ("model-decisions", self.calls), ("actions", self.actions)):
                save(folder/(name+".json"), data)
            derive(folder, folder/"analysis")
            self.assertEqual(check(folder)["enumerated_plans"], 108*128)
            table = folder/"analysis/pairs.csv"
            original = table.read_text(encoding="utf-8")
            table.write_text(original.replace(",34,", ",35,", 1), encoding="utf-8")
            with self.assertRaises(ValueError):
                check(folder)
