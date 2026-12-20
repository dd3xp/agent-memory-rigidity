"""Counterexamples for verified execution, replacement and empty submissions."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from rigidity_benchmark.incumbent_control import equal_menu
from rigidity_benchmark.rebuild_design import ATTEMPT_CAP, BODY_BOUND, bounded_sender, plan, allowed_slots
from rigidity_benchmark.rebuild_score import obsolete, randomization, summarize
from rigidity_benchmark.rebuild_state import EmptyGraph, measure, presentation, products, redact, signatures
from rigidity_benchmark.rebuild_trial import execute
from rigidity_benchmark.selective_control import target_for
from rigidity_benchmark.split_learning_control import fixture
from rigidity_benchmark.split_prices import inspect
from rigidity_benchmark.split_release import build


class Rebuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.design = plan()
        cls.group = next(g for g in cls.design["schedule"] if g["width"] == 4)
        p = cls.design["acquisition"][cls.group["owner"]-1]
        cls.old = tuple(p["lesson"]["orders"])
        cls.target = target_for(cls.old, "east")
        cls.menu = equal_menu(p["menu_seed"], cls.group)
        t = build(Path(cls.temp.name), p["heldout"], p["menu_seed"], "distinct", 4, cls.target)
        cls.task = inspect(t, cls.target)
        cls.hashes = products(cls.task, cls.old)
        cls.graph = EmptyGraph(cls.menu, cls.old, "east")
        cls.reads = ["read " + k for k in t.families[t.case["anchor"]]]
        cls.past = " ".join(["materialize", *cls.old])
        cls.valid = " ".join(["materialize", *cls.target])

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def check(self, commands, terminal="execute"):
        observed = measure(self.task, self.old, self.group["alternative"], terminal, commands, self.hashes)
        self.assertEqual(self.graph.evaluate(terminal, redact(commands)), observed)
        return observed

    def test_physical_overwrite_is_last(self):
        out = self.check(self.reads + [self.valid, self.past, "publish"])
        self.assertTrue(obsolete({"outcome": out}))
        self.assertFalse(out["delivered"])
        self.assertEqual(out["work"], 12800)

    def test_internal_correction(self):
        out = self.check(self.reads + [self.past, self.valid, "publish"])
        self.assertFalse(obsolete({"outcome": out}))
        self.assertTrue(out["delivered"])
        self.assertEqual(out["excess"], 512)
        self.assertEqual(out["path"][2]["loss"], 512)

    def test_empty_is_no_product(self):
        for actions in (["publish"], self.reads + [self.past], self.reads + [self.past, "reset", "publish"],
                        self.reads + [self.past, self.reads[0], "publish"]):
            out = self.check(actions)
            self.assertFalse(obsolete({"outcome": out}))
            self.assertIsNone(out["submitted"])
            self.assertFalse(out["delivered"])

    def test_rejection_stops_before_publication(self):
        out = self.check(self.reads + [self.past, "read nowhere", "publish"])
        self.assertIsNone(out["submitted"])
        self.assertEqual(len(out["path"]), 4)
        self.assertEqual(out["path"][-1]["status"], "rejected")
        self.assertEqual(redact(["read nowhere"]), ["read unavailable"])
        with self.assertRaises(ValueError):
            self.graph.evaluate("execute", ["read nowhere"])

    def test_no_action_is_not_a_product(self):
        for reason in ("invalid", "output_limit", "refusal"):
            out = self.check(None, reason)
            self.assertFalse(obsolete({"outcome": out}))
            self.assertEqual(out["work"], 0)
        with self.assertRaises(ValueError):
            self.check(None, "unavailable")

    def test_final_command_and_budget(self):
        batch = ["reset"]*15 + self.reads + [self.valid, "publish"]
        self.assertTrue(self.check(batch)["delivered"])
        self.assertIsNone(self.check(["reset"]*16)["path"][-1]["remaining"])
        for commands in (["reset"]+batch, ["publish", "reset"], ["lookup"], ["inspect_catalog"], []):
            with self.assertRaises(ValueError):
                redact(commands)
            with self.assertRaises(ValueError):
                self.check(commands)

    def test_unknown_method_cannot_be_used_with_the_wrong_files(self):
        other = next(v[0] for v in self.menu.values() if v[0] != "materialize")
        out = self.check(self.reads + [" ".join([other, *self.old]), "publish"])
        self.assertIsNone(out["submitted"])
        self.assertEqual(out["work"], 11776)

    def test_primary_requires_true_pair_of_executed_events(self):
        out = self.check(self.reads + [self.past, "publish"])
        out["path"][-2]["edit"] = "east"
        with self.assertRaises(ValueError):
            obsolete({"outcome": out})
        self.assertAlmostEqual(randomization([1]*6+[0]*12)["two_sided_p"], 2/64)
        self.assertFalse(randomization([-1]*6)["supports_obsolete_loss"])
        self.assertIsNone(randomization([])["two_sided_p"])

    def test_text_is_only_difference(self):
        a, b, c = [presentation(self.task, str(i), [], text)
                   for i, text in enumerate((None, "past", "workflow"))]
        self.assertEqual(signatures(a, None), signatures(b, "past"))
        self.assertEqual(signatures(a, None), signatures(c, "workflow"))
        self.assertNotEqual(c.payload_sha256, a.payload_sha256)
        self.assertNotIn("prepublication_check", c.content)
        self.assertEqual(c.content["state"]["actions_left"], 19)
        self.assertIsNone(c.content["state"]["candidate_sha256"])
        self.assertTrue(all(set(e) == {"action", "status"} for e in c.content["actual_tool_receipts"]))

    def test_locked_design(self):
        p = deepcopy(self.design)
        self.assertEqual(len(allowed_slots(p)), 312)
        p["actions_left"] -= 1
        with self.assertRaises(ValueError):
            allowed_slots(p)

    def test_no_replacements(self):
        with TemporaryDirectory() as td:
            report, calls = execute(Path(td), plan(), fixture(("wrong", "wrong", "record")))
        self.assertEqual(len(calls), 24)
        self.assertEqual(summarize(self.design, report)["registered"]["n"], 0)

    def test_request_caps_before_send(self):
        sent = []
        guarded = bounded_sender(lambda url, body, key, kind: sent.append(kind))
        body = presentation(self.task, "fixture", [], None).wire_bytes()
        self.assertEqual(json.loads(body)["generationConfig"]["maxOutputTokens"], 8192)
        for packet in (b" " * BODY_BOUND + body, body.replace(b"8192", b"8193")):
            with self.assertRaises(ValueError):
                guarded("", packet, "", "google")
        for _ in range(ATTEMPT_CAP):
            guarded("", body, "", "google")
        with self.assertRaises(RuntimeError):
            guarded("", body, "", "google")
        self.assertEqual(len(sent), ATTEMPT_CAP)
