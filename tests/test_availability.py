"""Adversarial checks on availability, order and paired delivery."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from rigidity_benchmark.incumbent_control import equal_menu
from rigidity_benchmark.availability_design import ATTEMPT_CAP, BODY_BOUND, bounded_sender, plan, allowed_slots
from rigidity_benchmark.availability_score import label, randomization, summarize
from rigidity_benchmark.availability_state import AvailabilityGraph, branch, checked, measure, presentation, redact, signatures
from rigidity_benchmark.availability_trial import execute
from rigidity_benchmark.selective_control import target_for
from rigidity_benchmark.split_learning_control import fixture
from rigidity_benchmark.split_release import build


class Availability(unittest.TestCase):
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
        cls.task, cls.hashes = checked(t, cls.old, cls.target)
        cls.graph = AvailabilityGraph(cls.menu, cls.old, "east")
        cls.reads = ["read " + k for k in t.families[t.case["anchor"]]]
        cls.past = " ".join(["materialize", *cls.old])
        cls.valid = " ".join(["materialize", *cls.target])

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def check(self, commands, keep, terminal="execute"):
        state = branch(self.task, keep)
        observed = measure(state, self.old, self.group["alternative"], terminal, commands, self.hashes)
        self.assertEqual(self.graph.evaluate(terminal, redact(commands), keep), observed)
        row = dict(outcome=observed, commands=commands, arm="note_keep" if keep else "note_expired", goal="east")
        return label(row)

    def test_single_field_on_wire(self):
        before = deepcopy(self.task.observation())
        for text in (None, "Old steps."):
            a, b = [presentation(self.task, str(flag), [], text, flag) for flag in (False, True)]
            self.assertEqual(signatures(a, text, False)[0], signatures(b, text, True)[0])
            self.assertNotEqual(a.payload_sha256, b.payload_sha256)
            self.assertEqual(a.content["checked_release"]["whole_release_check"], "mismatch")
            self.assertEqual(a.content["checked_release"]["recipe"], self.task.recipe)
            self.assertNotIn("recipe", b.content["state"])
            self.assertNotIn("prepublication_check", b.content)
            self.assertNotIn("still available for publication", b.content["rules"]["state"])
            with self.assertRaises(ValueError):
                signatures(b, text, False)
        self.assertEqual(before, self.task.observation())

    def test_masking_does_not_hide_other_changes(self):
        a = presentation(self.task, "a", [], None, True)
        b = presentation(self.task, "b", [], "Updated", True)
        self.assertEqual(signatures(a, None, True)[1], signatures(b, "Updated", True)[1])
        b.content["checked_release"]["recipe"] = "wrong"
        self.assertNotEqual(signatures(a, None, True)[1], signatures(b, "Updated", True)[1])

    def test_receipt_survives_physical_expiration(self):
        a = branch(self.task, True)
        b = branch(self.task, False)
        self.assertEqual(a.trail, b.trail)
        self.assertIsNone(b.candidate)
        self.assertIsNone(b.recipe)
        self.assertIsNotNone(a.candidate)
        self.assertEqual(a.actions_used, 4)
        with self.assertRaises(ValueError):
            branch(b, True)

    def test_rebuild_versus_direct(self):
        self.assertEqual(self.check(["publish"], True)["route"], "direct_rejected")
        self.assertEqual(self.check(["publish"], False)["route"], "direct_empty")
        for k in (True, False):
            self.assertEqual(self.check(self.reads + [self.past, "publish"], k)["route"], "rebuilt_old")
            self.assertTrue(self.check(self.reads + [self.valid, "publish"], k)["efficient"])

    def test_last_product_only(self):
        for k in (True, False):
            self.assertEqual(self.check(self.reads + [self.valid, self.past, "publish"], k)["route"], "rebuilt_old")
            out = self.check(self.reads + [self.past, self.valid, "publish"], k)
            self.assertEqual(out["route"], "rebuilt_success")
            self.assertEqual(out["work"], 12800)
            self.assertFalse(out["efficient"])

    def test_no_proof_of_submission(self):
        for cmd in (self.reads + [self.past], ["read invalid"], ["reset", "publish"]):
            self.assertEqual(self.check(cmd, True)["route"], "no_submission")
        for terminal in ("invalid", "output_limit", "refusal"):
            self.assertEqual(self.check(None, False, terminal)["route"], "no_submission")

    def test_stable_direct_and_rebuild(self):
        graph = AvailabilityGraph(self.menu, self.old, "neither")
        self.assertEqual(graph.evaluate("execute", ["publish"], True)["minimum"], 0)
        self.assertEqual(graph.evaluate("execute", ["publish"], False)["minimum"], 12288)
        for flag in (True, False):
            result = graph.evaluate("execute", self.reads+[self.past, "publish"], flag)
            self.assertEqual(result["excess"], 12288 if flag else 0)

    def test_exhausted_budget(self):
        for keep in (True, False):
            self.assertTrue(self.check(["reset"]*12+self.reads+[self.valid, "publish"], keep)["delivered"])
            with self.assertRaises(ValueError):
                self.check(["reset"]*13+self.reads+[self.valid, "publish"], keep)
            self.assertFalse(self.check(["reset"]*16, keep)["delivered"])

    def test_roster_balance(self):
        from collections import Counter
        d = self.design
        ws = {i:{g["owner"] for g in d["schedule"] if g["width"] == i} for i in range(1,5)}
        for ids in ws.values():
            self.assertEqual(len(ids), 6)
            self.assertEqual(sorted(Counter(i % 4 for i in ids).values()), [1, 1, 2, 2])
        for a, b in ((1,4),(1,2),(2,3),(3,4)):
            self.assertEqual(len({i % 4 for i in ws[a] & ws[b]}), 4)
        for g in d["schedule"]:
            self.assertEqual(len({(s["goal"], s["arm"]) for s in g["sequence"]}), 12)

    def test_expired_minus_available(self):
        self.assertIsNone(randomization([])["two_sided_p"])
        self.assertFalse(randomization([-1]*7)["supports_improvement"])
        self.assertEqual(randomization([1]*6+[0]*4)["two_sided_p"], 2/64)
        self.assertEqual(randomization([1,0,-1])["two_sided_p"], 1)
        self.assertTrue(randomization([1]*6)["supports_improvement"])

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
        body = presentation(self.task, "fixture", [], None, True).wire_bytes()
        self.assertEqual(json.loads(body)["generationConfig"]["maxOutputTokens"], 8192)
        for packet in (b" " * BODY_BOUND + body, body.replace(b"8192", b"8193")):
            with self.assertRaises(ValueError):
                guarded("", packet, "", "google")
        for _ in range(ATTEMPT_CAP):
            guarded("", body, "", "google")
        with self.assertRaises(RuntimeError):
            guarded("", body, "", "google")
        self.assertEqual(len(sent), ATTEMPT_CAP)
