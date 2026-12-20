"""Synthetic histories only. No endpoint access or private memories."""
from copy import deepcopy
from itertools import permutations
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.durable_native import DurableNative, NativeArchive
from rigidity_benchmark.incumbent_design import plan as previous
from rigidity_benchmark.reminder_control import scripted
from rigidity_benchmark.reminder_design import ARMS, CAP, allowed_slots, plan
from rigidity_benchmark.reminder_score import balance, randomization, summarize
from rigidity_benchmark.reminder_text import render, size
from rigidity_benchmark.reminder_trial import execute, prepare
from rigidity_benchmark.runner import Reply
from rigidity_benchmark.split_learning_control import fixture
from tests.test_incumbent import native_fixture
from tests.test_selective import synthetic


def lengths(d, w, f=1000):
    cells = plan()["schedule"][0]["sequence"][:3]
    tokens = dict(record=d, note=w, facts=f)
    return [dict(slot=s["slot"], physical_attempts=[dict(usage=dict(input_tokens=tokens[s["arm"]]))])
            for s in cells]


class Reminder(unittest.TestCase):
    def test_orders_and_fresh_inputs(self):
        layout = plan()
        self.assertEqual(len(allowed_slots(layout)), CAP)
        def seeds(p):
            return {v for r in p["acquisition"] for v in (*r["lesson"]["seeds"], r["heldout"])}
        self.assertFalse(seeds(previous()) & seeds(layout))
        self.assertEqual(len(seeds(layout)), 24)
        orders = set()
        for g in layout["schedule"]:
            for i in range(0, 9, 3):
                block = g["sequence"][i:i+3]
                self.assertEqual(len({e["goal"] for e in block}), 1)
                orders.add(tuple(e["arm"] for e in block))
        self.assertEqual(orders, set(permutations(ARMS)))
        layout["schedule"][0]["sequence"].reverse()
        with self.assertRaises(ValueError):
            allowed_slots(layout)

    def test_token_balance_boundaries(self):
        self.assertTrue(balance(plan(), lengths(1110, 1100))["passed"])
        self.assertFalse(balance(plan(), lengths(1111, 1100))["passed"])
        self.assertFalse(balance(plan(), lengths(1150, None))["passed"])
        self.assertFalse(balance(plan(), lengths(1100, 1000))["passed"])
        self.assertFalse(balance(plan(), [])["passed"])
        with self.assertRaises(ValueError):
            balance(plan(), lengths(1100, 1100)[1:])

    def test_error_cancellation(self):
        rows = lengths(1180, 1200) + lengths(1220, 1200)
        cells = plan()["schedule"][0]["sequence"][3:6]
        for row in rows[3:]:
            arm = allowed_slots(plan())[row["slot"]]["arm"]
            row["slot"] = next(e["slot"] for e in cells if e["arm"] == arm)
        self.assertTrue(balance(plan(), rows)["passed"])
        for r in rows:
            if allowed_slots(plan())[r["slot"]]["arm"] == "record":
                u = r["physical_attempts"][-1]["usage"]
                u["input_tokens"] += -20 if u["input_tokens"] < 1200 else 20
        self.assertFalse(balance(plan(), rows)["passed"])

    def test_signed_criterion(self):
        self.assertFalse(randomization([1]*5)["supports_direct_loss"])
        self.assertTrue(randomization([1]*6 + [0]*58)["supports_direct_loss"])
        self.assertFalse(randomization([-1]*6)["supports_direct_loss"])
        self.assertEqual(randomization([1]*6 + [-1]*2)["record_failed_direct"], 2)
        self.assertIsNone(randomization([])["two_sided_p"])

    def test_no_history_qualifies(self):
        with TemporaryDirectory() as td:
            report, calls = execute(Path(td), plan(), fixture(("wrong", "wrong", "record")), workers=3)
        self.assertEqual(len(calls), 24)
        self.assertEqual(summarize(plan(), report)["registered"]["n"], 0)

    def test_length_only_and_failed_old_episodes(self):
        from rigidity_benchmark.incumbent_learning import learn
        from rigidity_benchmark.reminder_design import assignments
        lesson = assignments()[0].lesson
        for i in (0, 1):
            modes = ["deliver", "deliver", "record"]
            modes[i] = "wrong"
            with TemporaryDirectory() as td:
                history, _ = learn(Path(td), lesson, fixture(modes))
            facts = history["facts"]
            short = render(facts, size("a"))
            self.assertEqual(short, render(facts, size("b")))
            self.assertGreater(len(short.split()), 1)
            self.assertIn("Publication failed.", short)
            self.assertIn("Publication succeeded.", short)
            self.assertIn(lesson.orders[0], short)
            self.assertTrue(short.endswith("."))
            with self.assertRaises(ValueError):
                render(facts, "raw text")
            with self.assertRaises(ValueError):
                render(facts[:1], size("a"))

    def test_match_payload_and_reverse(self):
        cases = {}
        roster = plan()
        slots = allowed_slots(roster)
        def respond(req):
            s = slots[req.slot]
            if s["block"] > 1:
                return fixture(("wrong", "wrong", "record"))(req)
            if s["phase"] == "evaluation":
                c = deepcopy(req.content)
                note = c.pop("saved_experience", None)
                self.assertEqual(note is None, s["arm"] == "facts")
                cases.setdefault((s["folder"], s["goal"]), {})[s["arm"]] = c, note
            return scripted(req)
        with TemporaryDirectory() as td:
            report, calls = execute(Path(td), roster, respond)
            self.assertEqual(len(calls), 60)
            self.assertEqual(len(cases), 12)
            for arm in ARMS:
                self.assertEqual(len({t[arm][1] for t in cases.values()}), 1)
            for t in cases.values():
                self.assertEqual(t["facts"][0], t["record"][0])
                self.assertEqual(t["facts"][0], t["note"][0])
                self.assertNotEqual(t["note"][1], t["record"][1])
            bad = deepcopy(report["histories"])
            bad[0]["note"] = "edited"
            with self.assertRaises(ValueError):
                prepare(Path(td)/"bad", roster, bad)
        self.assertEqual(summarize(roster, report)["registered"]["net"], 8)
        for i in range(0, len(report["rows"]), 3):
            members = {r["arm"]: r for r in report["rows"][i:i+3]}
            a, b = members["note"], members["record"]
            for field in ("commands", "outcome"):
                a[field], b[field] = b[field], a[field]
        self.assertEqual(summarize(roster, report)["registered"]["net"], -8)
        report["rows"].pop()
        with self.assertRaises(ValueError):
            summarize(roster, report)

    def test_two_failures_excluded_from_signs(self):
        def respond(req):
            if int(req.slot[7:]) <= 24:
                return scripted(req) if int(req.slot[7:]) <= 3 else fixture(("wrong","wrong","record"))(req)
            if req.content.get("saved_experience", "").startswith(("replay", "select")):
                return synthetic(req, ["publish"])
            return synthetic(req, ["reset", "publish"])
        with TemporaryDirectory() as td:
            data, _ = execute(Path(td), plan(), respond)
        summary = summarize(plan(), data)
        self.assertEqual(summary["registered"]["no_contribution"], 8)
        self.assertTrue(all(r["note"]["direct"] and not r["record"]["direct"] for r in summary["changed"]))

    def test_native_wire_reconstruction(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            roster = plan()
            adapter = DurableNative(root, allowed_slots(roster), {"google": "unused"}, {"google": "fixture"},
                                    sender=native_fixture())
            report, calls = execute(root/"suite", roster, adapter, workers=4)
            self.assertEqual(len(calls), 312)
            archive = NativeArchive(root)
            self.assertEqual((report, calls), execute(root/"suite", roster, archive))
            archive.complete()
            self.assertEqual(summarize(roster, report)["registered"]["n"], 64)

    def test_unknown_stops(self):
        seen = []
        def error(req):
            seen.append(req.slot)
            return Reply(req.model, "unknown", None, (dict(status="unknown", usage={}),), "fixture")
        with TemporaryDirectory() as td, self.assertRaises(ValueError):
            execute(Path(td), plan(), error)
        self.assertEqual(seen, ["formal-0001"])
