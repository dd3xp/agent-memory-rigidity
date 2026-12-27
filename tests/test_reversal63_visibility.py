"""Synthetic memory-visibility checks use neither real prompts nor a provider."""

from copy import deepcopy
from hashlib import sha256
import json
import unittest

from research.build_reuse import canonical
from rigidity_benchmark import reversal63_design as d
from rigidity_benchmark import reversal63_trial as trial
from rigidity_benchmark.reversal63_visibility import certify
from rigidity_benchmark.rollup43_check import fixture


class VisibleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = d.build("83"*32)
        cls.bodies = {}

        def record(req):
            if "job" in req.content:
                cls.bodies[req.slot] = req.wire_bytes()
            return trial.scripted(req)

        cls.report, cls.audit, _ = trial.example(cls.plan, record)
        cls.calls = [c for c in cls.audit if c["phase"] == "evaluation"]

    def test_pre_and_post_action_are_distinct(self):
        sample = certify(self.plan, self.report, self.audit, self.bodies.__getitem__)
        self.assertEqual(sample["workflow_field_absent"], 64)
        self.assertEqual(sample["workflow_field_exact"], 64)
        self.assertEqual(sample["root_pairs_identical_after_removal"], 32)
        self.assertEqual(sample["matched_dispatch_inputs_after_removal"], 16)
        self.assertEqual(sample["different_services"], 16)

    def test_edited_once_or_extra_info_rejected(self):
        for mode in ("extra_note", "wrong_text", "facts_changed", "tool_changed", "other_tariff"):
            audit = deepcopy(self.calls)
            call = audit[2 if mode == "wrong_text" else 0]
            body = json.loads(self.bodies[call["slot"]])
            part = body["contents"][0]["parts"][0]
            packet = json.loads(part["text"])
            if mode in ("extra_note", "wrong_text"):
                packet["saved_experience"] = "bundle"
            elif mode == "facts_changed":
                packet["history"][0]["paid_total"] += 4
            elif mode == "tool_changed":
                body["tools"][0]["functionDeclarations"].reverse()
            else:
                packet["job"]["services_per_ticket"][0]["price"] += 1
            part["text"] = canonical(packet).decode()
            wire = canonical(body)
            call["payload_sha256"] = sha256(wire).hexdigest()
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                certify(self.plan, self.report, audit, {**self.bodies, call["slot"]: wire}.__getitem__)

    def test_unannounced_duplicate_not_counted(self):
        with self.assertRaises(ValueError):
            certify(self.plan, self.report, self.audit+self.calls[:1], self.bodies.__getitem__)

    def test_no_note_or_incomplete_choice(self):
        wires = {}

        def record(req):
            wires[req.slot] = req.wire_bytes()
            if req.slot in ("formal-0005", "formal-0019"):
                return fixture(req, "bad", {})
            return trial.scripted(req)

        report, audit, _ = trial.example(self.plan, record)
        summary = certify(self.plan, report, audit, wires.__getitem__)
        self.assertEqual(summary["admitted"], 15)
        self.assertEqual(summary["missing_root_pairs"], 2)
        self.assertEqual(summary["missing_one_or_both_dispatch_calls"], 1)
        self.assertEqual(summary["dispatch_pairs"], 29)
