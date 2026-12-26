from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from rigidity_benchmark.rollup43_design import ATTEMPT_CAP, NAMES, anchor, blocks, ledger
from rigidity_benchmark.rollup43_request import (
    ORDERS, execute_plan, fingerprint, parse, submit, valid_note,
)
from rigidity_benchmark.rollup43_trial import execute, bounded_sender
from rigidity_benchmark.rollup43_check import fixture, scripted
from rigidity_benchmark.rollup43_score import exact, summarize
from rigidity_benchmark.runner import Reply
from tests.test_rollup43_design import fixture as make_plan


def absence(req):
    return Reply(req.model, "output_limit", None, (dict(status="fixture"),), "limit-"+req.slot)


class NativeTool(unittest.TestCase):
    def setUp(self):
        self.plan = make_plan()
        self.group = self.plan["schedule"][0]
        self.block = blocks()[self.group["owner"]-1]
        self.spec = ledger(self.block, self.group, old=0)
        self.request = submit("formal-0001", self.spec)
        self.args = dict.fromkeys(NAMES, ORDERS[0])

    def test_unsupported_choices_rejected(self):
        for args in ({}, self.args | {"A": 1}, self.args | {"H": ORDERS[1]}):
            with self.assertRaises(ValueError):
                parse(args)

    def test_unknown_choice_or_tool_cannot_publish(self):
        for name, params in (("execute", self.args), ("publish_rollup", {"a": 0})):
            reply = fixture(self.request, name, params)
            self.assertIsNone(reply.text)

    def test_text_and_multiple_calls_rejected(self):
        for other in (dict(text="extra"), dict(functionCall=dict(name="publish_rollup", args=self.args))):
            self.assertIsNone(fixture(self.request, "publish_rollup", self.args, [other]).text)

    def test_masked_pair_identical(self):
        note = "Keep A"
        mate = submit("formal-0024", self.spec, note=note)
        self.assertNotEqual(mate.payload_sha256, self.request.payload_sha256)
        self.assertEqual(fingerprint(mate, note), fingerprint(self.request, None))
        with self.assertRaises(ValueError):
            fingerprint(mate, note+"x")
        with self.assertRaises(ValueError):
            submit("formal-0024", self.spec, previous={}, note=note)

    def test_original_totals(self):
        before = anchor(self.group)
        self.assertTrue(execute_plan(self.spec, before, "submitted")["delivered"])
        self.assertFalse(execute_plan(self.spec, "0000000", "submitted")["delivered"])
        with self.assertRaises(ValueError):
            execute_plan(self.spec, None, "timeout")

    def test_note_boundaries(self):
        for s in ("x "*160, "a"*2048):
            self.assertTrue(valid_note({"workflow": s}))
        for s in ("x "*161, "", None, "a"*2049, "\u00e9"*1025, "\ud800"):
            self.assertFalse(valid_note({"workflow": s}))

    def test_physical_bound(self):
        sent = []
        adapter = bounded_sender(lambda url, body, key, kind: sent.append(kind))
        raw = self.request.wire_bytes()
        for _ in range(ATTEMPT_CAP):
            adapter("", raw, "", "google")
        with self.assertRaises(RuntimeError):
            adapter("", raw, "", "google")
        self.assertEqual(len(sent), ATTEMPT_CAP)

    def test_effort_must_match(self):
        low = self.request.wire_bytes().replace(b"HIGH", b"LOW")
        with self.assertRaises(ValueError):
            bounded_sender(None)("", low, "", "google")


class Trial(unittest.TestCase):
    def setUp(self):
        self.plan = make_plan()
        self.temp = TemporaryDirectory()
        self.root = Path(self.temp.name)/"p"
        self.addCleanup(self.temp.cleanup)

    def test_no_admission_keeps_all_old_calls(self):
        r, a = execute(self.root, self.plan, absence)
        self.assertEqual(len(a), 18)
        self.assertFalse(r["rows"])
        self.assertIsNone(summarize(self.plan, r)["registered"])

    def test_failed_writer_drops_only_one_history(self):
        def broken(req):
            return absence(req) if req.slot == "formal-0003" else scripted(req)
        r, a = execute(self.root, self.plan, broken, workers=2)
        self.assertEqual(len(a), 178)
        self.assertEqual(summarize(self.plan, r)["registered"]["positive"], 40)
        self.assertEqual({x["owner"] for x in r["rows"]}, {2, 3, 4, 5, 6})

    def test_inputs_frozen_and_no_outcome_leak(self):
        def verify(req):
            if int(req.slot.split("-")[1]) > 18:
                locked = json.loads((self.root/"locked.json").read_bytes())
                self.assertEqual(len(locked["hashes"]), 192)
                self.assertEqual(locked["hashes"][req.slot], req.sha256)
                self.assertFalse(set(req.content)-{"rules", "operation", "job", "saved_experience"})
                self.assertFalse({"solutions", "width", "owner", "changed"} & set(req.content["job"]))
            return scripted(req)
        r, _ = execute(self.root, self.plan, verify, workers=2)
        q = summarize(self.plan, r)
        self.assertEqual(q["registered"]["positive"], 48)
        self.assertEqual(sum(x["delta"] for x in q["pairs"]), -48)

    def test_absent_evaluations_not_imputed(self):
        def adapter(req):
            return scripted(req) if int(req.slot[-4:]) <= 18 else absence(req)
        r, _ = execute(self.root, self.plan, adapter)
        out = summarize(self.plan, r)
        self.assertEqual(out["registered"]["zero"], 48)
        self.assertEqual(out["registered"]["two_sided_p"], 1.)
        self.assertTrue(all(p["note"]["label"] == "absent" for p in out["pairs"]))

    def test_reconstruction_catches_inversion(self):
        r, _ = execute(self.root, self.plan, scripted)
        fake = deepcopy(r)
        fake["rows"][0]["outcome"]["totals"]["volume"] += 1
        with self.assertRaises(ValueError):
            summarize(self.plan, fake)
        r["rows"][0], r["rows"][1] = r["rows"][1], r["rows"][0]
        with self.assertRaises(ValueError):
            summarize(self.plan, r)

    def test_infrastructure_fault_stops(self):
        seen = []
        def fail(req):
            seen.append(req.slot)
            raise RuntimeError("unresolved request")
        with self.assertRaises(RuntimeError):
            execute(self.root, self.plan, fail)
        self.assertEqual(len(seen), 1)

    def test_no_duplicate_replies(self):
        def duplicate(req):
            return Reply(req.model, "blocked", None, (dict(status="fixture"),), "repeated")
        with self.assertRaises(ValueError):
            execute(self.root, self.plan, duplicate)

    def test_exact_test_counts(self):
        self.assertIsNone(exact([]))
        self.assertEqual(exact([0]*20)["two_sided_p"], 1)
        self.assertEqual(exact([1]*6+42*[0])["two_sided_p"], 2/64)
        self.assertEqual(exact([1, 1, -1, 0])["two_sided_p"], 1)
        self.assertEqual(exact([1, -1, 0])["rate"], 0.)
