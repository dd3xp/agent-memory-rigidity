"""Behavioral and accounting checks using local fixtures only."""

from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import schedule56_design as d
from rigidity_benchmark import schedule56_request as req
from rigidity_benchmark import schedule56_score as score
from rigidity_benchmark import schedule56_trial as pilot
from rigidity_benchmark.rollup43_check import fixture


def policy(override=lambda job, note: False):
    def decide(r):
        if r.memory:
            return fixture(r, "save_workflow", {"workflow": "Book standing."})
        job = r.content["job"]
        if not override(job, "saved_experience" in r.content):
            if "lookup" in r.actions() and job["standing"] == 18 and job["sale_probability"] == [3, 4]:
                return fixture(r, "lookup", {})
            if "book_alternative" in r.actions():
                price = job["alternatives_by_rate"][0][0]
                if price < job["standing"]:
                    return fixture(r, "book_alternative", dict(rate=price, ordinal=1))
        return fixture(r, "book_standing", {})
    return decide


def simulate(adapter, reverse=False):
    plan = d.build("14"*32)
    allocation = [int(reverse)]*d.PAIRS
    with TemporaryDirectory() as tmp:
        report, audit = pilot.execute(Path(tmp)/"trial", plan, adapter, allocation)
    return plan, report, audit


def count_low(job):
    if "sale_low_count" in job:
        return job["sale_low_count"]
    return sum(n for rate, n in job.get("alternatives_by_rate", []) if rate <= 15)


class Experiments(unittest.TestCase):
    def test_rational_early_and_late_behavior(self):
        plan, report, audit = simulate(policy())
        self.assertEqual(len(audit), 9+102+24)
        x = score.summarize(plan, report)
        self.assertEqual((x["pairs"], x["retire"]), (51, True))
        for row in x["cells"]:
            self.assertEqual((row["joint"], row["work_gap"]), (3, 0))
            for key in d.ARMS:
                self.assertEqual(row[key]["optimal"], 3)
        self.assertFalse(any(c["recurrence"] for c in x["comparisons"]))

    def test_only_the_manipulated_axis_moves(self):
        for axis in ("width", "savers"):
            def change(job, note):
                return note and (job["alternatives"] == 320 if axis == "width" else count_low(job) == 8)
            plan, report, _ = simulate(policy(change))
            x = score.summarize(plan, report)
            for c in x["comparisons"][:2]:
                self.assertEqual([a["axis"] for a in c["axes"] if a["forward"]], [axis])
            self.assertTrue(x["comparisons"][1]["recurrence"])
            self.assertFalse(x["retire"])

    def test_facts_instead_of_procedure_can_lose(self):
        plan, report, _ = simulate(policy(lambda j, note: not note and j["alternatives"] == 320), True)
        x = score.summarize(plan, report)
        for c in x["comparisons"][:2]:
            self.assertFalse(c["recurrence"])
            self.assertEqual(c["axes"][0]["decision"]["negative"], 3)
            self.assertEqual(c["paired_net"], -6)

    def test_preserve_fee_when_booking_fails(self):
        def bot(r):
            if "book_alternative" in r.actions():
                return fixture(r, "book_alternative", dict(rate=15, ordinal=1000))
            return pilot.scripted(r)
        plan, report, audit = simulate(bot)
        self.assertEqual(len(audit), 168)
        for row in score.summarize(plan, report)["cells"]:
            self.assertEqual((row["neither"], row["facts"]["failed_work"]), (3, 6))
            self.assertIsNone(row["work_gap"])

    def test_identical_bill_and_different_late_losses(self):
        for sale, cost in ((True, 4), (False, 0)):
            row = dict(start="optional", width=40, low_count=2, changed=True, tickets=3, sale=sale)
            result = score.trace(d.market(row), "ABCDEF", dict(action="lookup"), dict(action="book_standing"))
            x = score.measures(row, result)
            self.assertEqual((x["work"], x["initial"], x["booking"]), (20, 0, cost))
            self.assertEqual(x["surprise"], 3-cost)

    def test_missing_is_not_a_direct_booking(self):
        def bot(r):
            if "saved_experience" in r.content:
                return fixture(r, "absent", {})
            return policy()(r)
        plan, report, _ = simulate(bot)
        x = score.summarize(plan, report)
        for c in x["comparisons"]:
            self.assertFalse(c["complete"] or c["recurrence"] or any(a["forward"] for a in c["axes"]))
        for row in x["cells"]:
            self.assertEqual((row["procedure"]["missing"], row["facts"]["only"]), (3, 3))

    def test_old_bundle_is_required(self):
        def bot(r):
            return fixture(r, "save_workflow", {}) if r.memory else pilot.scripted(r)
        plan, report, calls = simulate(bot)
        self.assertEqual(len(calls), 12)
        self.assertFalse(score.summarize(plan, report)["estimate"])

    def test_detect_tampering(self):
        plan, report, _ = simulate(policy())
        for event in ("arm", "sale", "owner"):
            altered = deepcopy(report)
            altered["rows"][0][event] = None
            with self.assertRaises(ValueError):
                score.summarize(plan, altered)
        report["rows"][0]["outcome"]["work"] = 0
        with self.assertRaises(ValueError):
            score.summarize(plan, report)

    def test_reject_ineligible_or_bogus_calls(self):
        env = ("optional", 40, 2, True, 3, False)
        job = d.material(env, "ABCDEF")
        r = req.decide("trial", job, [])
        self.assertIsNone(fixture(r, "book_alternative", dict(rate=14, ordinal=1)).text)
        self.assertIsNone(fixture(r, "lookup", {}, [dict(text="response")]).text)
        with self.assertRaises(ValueError):
            req.bare(r, env, list("ABCDEF"), False, [], "mismatch")
        r = req.decide("test", d.material(env, "ABCDEF", True), [])
        self.assertIsNone(fixture(r, "lookup", {}).text)
        self.assertIsNone(fixture(r, "book_alternative", dict(rate=19, ordinal=True)).text)
        with self.assertRaises(ValueError):
            score.trace((*d.LATE[0], True), "ABCDEF", dict(action="lookup"))

    def test_only_high_with_serial_bounded_sends(self):
        r = req.decide("trial", d.material((*d.EARLY[0], False), "ABCDEF"), [])
        guard = pilot.bounded_sender(lambda *args: None)
        body = json.loads(r.wire_bytes())
        body["generationConfig"]["thinkingConfig"]["thinkingLevel"] = "LOW"
        with self.assertRaises(ValueError):
            guard(None, json.dumps(body).encode(), None, "google")
        for _ in range(d.ATTEMPT_CAP):
            guard(None, r.wire_bytes(), None, "google")
        with self.assertRaises(ValueError):
            guard(None, r.wire_bytes(), None, "google")
