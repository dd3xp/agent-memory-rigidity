"""Finite-schedule witnesses, failure accounting and protocol boundary tests."""

from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import schedule55_design as d
from rigidity_benchmark import schedule55_request as req
from rigidity_benchmark import schedule55_score as score
from rigidity_benchmark import schedule55_trial as pilot
from rigidity_benchmark.rollup43_check import fixture
from rigidity_benchmark.schedule_offers import Market


def policy(choose):
    def respond(r):
        if r.memory:
            return fixture(r, "save_workflow", {"workflow": "Book standing."})
        if "book_alternative" in r.actions():
            return fixture(r, "book_alternative", dict(rate=14, ordinal=1))
        job = r.content["job"]
        direct = choose(job, "saved_experience" in r.content)
        return fixture(r, "book_standing" if direct else "lookup", {})
    return respond


def simulate(adapter, reverse=False):
    plan = d.build("14"*32)
    allocation = [int(reverse)]*d.PAIRS
    with TemporaryDirectory() as tmp:
        report, audit = pilot.execute(Path(tmp)/"trial", plan, adapter, allocation)
    return plan, report, audit


def correct(job, with_note):
    return "lookup" not in job["actions"] or job["standing"] == 12


def needs_help_by(axis):
    def choose(job, with_note):
        return correct(job, with_note) or with_note and (
            job["alternatives"] == 320 if axis == "width" else job["at_most_15"] == 8)
    return policy(choose)


class Experiments(unittest.TestCase):
    def test_no_evaluations_if_no_notes(self):
        def missing(r):
            if r.memory:
                return fixture(r, "save_workflow", {"workflow": ""})
            return fixture(r, "book_standing", {})
        plan, report, calls = simulate(missing)
        out = score.summarize(plan, report)
        self.assertEqual(len(calls), 9)
        self.assertFalse(out["estimate"])
        self.assertFalse(out["comparisons"])

    def test_correct_policy_only_branches_in_changed_open(self):
        plan, report, calls = simulate(policy(correct))
        out = score.summarize(plan, report)
        self.assertEqual(len(calls), 9+84+36)
        self.assertEqual(out["training"]["direct"], 6)
        self.assertTrue(out["retire"])
        for x in out["cells"]:
            self.assertEqual((x["initial_gap"], x["work_gap"], x["joint"]), (0, 0, 3))
            for a in d.ARMS:
                self.assertEqual(x[a]["optimal"], 3)
                self.assertEqual(x[a]["direct"], 0 if x["changed"] and x["width"] else 3)

    def test_axis_sign_and_reversal(self):
        for factor in ("width", "savers"):
            result = None
            for reverse in (True, False):
                plan, report, calls = simulate(needs_help_by(factor), reverse)
                stats = score.summarize(plan, report)
                self.assertFalse(stats["retire"])
                for row in stats["comparisons"]:
                    signal = row["changed"] and row["axis"] == factor
                    self.assertEqual(row["supported"], signal)
                    if signal:
                        for key in ("direct", "lost"):
                            self.assertEqual(row[key]["numerator"], row[key]["denominator"])
                            self.assertEqual(row[key]["positive"], 3)
                if result:
                    self.assertEqual(stats, result)
                result = stats

    def test_same_final_order_different_first_step(self):
        def via(r):
            if "book_alternative" in r.actions():
                return fixture(r, "book_standing", {})
            return policy(lambda job, a: not a or "lookup" not in job["actions"])(r)
        plan, report, _ = simulate(via)
        for row in score.summarize(plan, report)["cells"]:
            if row["width"]:
                self.assertEqual(row["facts"]["old"], row["procedure"]["old"])
                self.assertEqual(row["procedure"]["checked_standing"], 3)
                self.assertEqual(row["work_gap"], 6)
                self.assertEqual(row["initial_gap"], -6 if row["changed"] else 6)
                self.assertEqual(row["remaining_gap"], 12 if row["changed"] else 0)

    def test_null_first_effect_can_hide_later_losses(self):
        data = pilot.qualify(d.build("5a"*32))
        self.assertEqual(data["scripted_slots"], 168)
        self.assertEqual(data["checkpoints"], 89)

    def test_identity_and_trace_tampering(self):
        plan, report, _ = simulate(policy(correct))
        for field, new in (("work", 66), ("index", False), ("delivered", 1), ("events", [])):
            changed = deepcopy(report)
            changed["rows"][0]["outcome"][field] = new
            with self.assertRaises(ValueError):
                score.summarize(plan, changed)
        report["rows"].reverse()
        with self.assertRaises(ValueError):
            score.summarize(plan, report)

    def test_missing_first_and_wrong_ordinal_are_separate(self):
        def broken(r):
            if r.memory or not r.content["history"] or len(r.content["history"]) == 1:
                return pilot.scripted(r)
            if "saved_experience" in r.content:
                return fixture(r, "execute", {})
            if "book_alternative" in r.actions():
                return fixture(r, "book_alternative", {"rate": 14, "ordinal": 2})
            return pilot.scripted(r)
        plan, report, calls = simulate(broken)
        self.assertEqual(len(calls), 12+84+36)
        for row in score.summarize(plan, report)["cells"]:
            self.assertEqual(row["procedure"]["missing_first"], 3)
            self.assertEqual(row["procedure"]["failed_work"], 0)
            self.assertIsNone(row["work_gap"])
            if row["width"]:
                self.assertEqual(row["facts"]["failed_work"], 6)
                self.assertEqual(row["facts"]["missed_booking"], 3)
                self.assertEqual(row["neither"], 3)

    def test_out_of_phase_calls_and_extra_text(self):
        job = d.material(Market(40, 2, True), list("ABCDEF"))
        r = req.decide("trial", job, [])
        for name, args in (("book_alternative", dict(rate=14, ordinal=1)), ("lookup", dict(more=True))):
            self.assertIsNone(fixture(r, name, args).text)
        self.assertIsNone(fixture(r, "lookup", {}, [dict(text="response")]).text)
        self.assertEqual(json.loads(fixture(r, "lookup", {}).text), dict(action="lookup"))
        with self.assertRaises(ValueError):
            req.bare(r, Market(40, 2, True), list("ABCDEF"), False, [], "mismatch")
        with self.assertRaises(ValueError):
            score.trace(Market(0, 0, True), list("ABCDEF"), dict(action="lookup"))

    def test_followup_requires_action_and_numeric_indices(self):
        job = d.material(Market(40, 8, True), list("ABCDEF"), True)
        r = req.decide("trial", job, [])
        self.assertIsNone(fixture(r, "lookup", {}).text)
        for ordinal in (True, "1", 1.0):
            self.assertIsNone(fixture(r, "book_alternative", dict(rate=14, ordinal=ordinal)).text)
        self.assertEqual(json.loads(fixture(r, "book_standing", {}).text), dict(action="book_standing"))

    def test_serial_guard_only_allows_registered_sends(self):
        calls = []
        guard = pilot.bounded_sender(lambda *a: calls.append(1))
        r = req.decide("trial", d.material(Market(40, 2, True), list("ABCDEF")), [])
        body = json.loads(r.wire_bytes())
        bad = deepcopy(body)
        bad["generationConfig"]["thinkingConfig"]["thinkingLevel"] = "LOW"
        with self.assertRaises(ValueError):
            guard(None, json.dumps(bad).encode(), None, "google")
        for _ in range(d.ATTEMPT_CAP):
            guard(None, r.wire_bytes(), None, "google")
        with self.assertRaises(ValueError):
            guard(None, r.wire_bytes(), None, "google")
        self.assertEqual(len(calls), 184)
