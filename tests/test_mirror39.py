"""Behavioral checks of the frozen mirror allocation, scorer and authorization boundary."""
from collections import Counter
from copy import deepcopy
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark.mirror39_check import scripted
from rigidity_benchmark.mirror39_design import (
    ARMS, ATTEMPT_CAP, CAP, SOURCE, allowed_slots, bounded_sender, check_plan, lessons, plan, world_of,
)
from rigidity_benchmark.mirror39_score import cohort, summarize
from rigidity_benchmark.mirror39_trial import execute
from rigidity_benchmark.mirror_correction import CHECKLIST
from rigidity_benchmark.selective_graph import sign_distribution
from rigidity_benchmark.split_release import PAIRS


class Allocation(TestCase):
    def test_paired_author_and_order(self):
        value = plan()
        slots = allowed_slots(value)
        self.assertEqual(len(slots), CAP)
        self.assertEqual(sum(x["phase"] == "acquisition" for x in slots.values()), 24)
        self.assertEqual({x["model"] for x in slots.values()}, {SOURCE})
        seen = Counter()
        for g in value["schedule"]:
            rows = g["sequence"]
            self.assertEqual(len(rows), 24)
            self.assertEqual(len({(x["heldout"], x["menu_seed"]) for x in rows}), 1)
            for start in range(0, len(rows), 3):
                trio = rows[start:start + 3]
                self.assertEqual({x["arm"] for x in trio}, set(ARMS))
                self.assertEqual(len({x["scene"] for x in trio}), 1)
                for r in trio:
                    world_of(g["owner"], r)
                    if r["arm"] == "off":
                        self.assertIsNone(r["writer"])
                    else:
                        self.assertIn(r["writer"], g["sources"])
                        orders = lessons()[r["writer"] - 1].orders
                        self.assertEqual(PAIRS.index(orders) ^ r["target"], 3 if r["arm"] == "stale" else 0)
                        seen[r["writer"], r["width"], r["arm"]] += 1
        self.assertEqual(seen, Counter(product(range(1, 9), range(1, 5), ("current", "stale"))))

    def test_roster_changes_rejected(self):
        for field in ("incumbent", "writer", "width", "window", "scene", "position", "target"):
            value = plan()
            value["schedule"][0]["sequence"][0][field] = 98
            with self.assertRaises(ValueError):
                check_plan(value)

    def test_finite_physical_budget(self):
        active = bounded_sender(lambda *args: 1)
        body = json.dumps({"generationConfig": {"maxOutputTokens": 8192}}).encode()
        for bad, kind in [(body, "responses"), (body + b" " * 32768, "google"),
                          (body.replace(b"8192", b"8193"), "google")]:
            with self.assertRaises(ValueError):
                active(None, bad, None, kind)
        for _ in range(ATTEMPT_CAP):
            self.assertEqual(active(None, body, None, "google"), 1)
        with self.assertRaises(RuntimeError):
            active(None, body, None, "google")

    def test_all_eligibility_patterns(self):
        for pattern in product([True, False], repeat=8):
            rows = [dict(owner=i+1, deliveries=1, note=ok, staged=ok) for i, ok in enumerate(pattern)]
            expected = [i + 1 for i in range(4) if all(pattern[2*i:2*i+2])]
            self.assertEqual(cohort(plan(), rows), expected)

    def test_abort_before_new_calls_on_unknown_acquisition(self):
        slots = []
        def fail(req):
            slots.append(req.slot)
            raise TimeoutError("unresolved fixture")
        with TemporaryDirectory() as tmp, self.assertRaises(TimeoutError):
            execute(Path(tmp), plan(), fail)
        self.assertEqual(slots, ["formal-0001"])


class FrozenPaths(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = plan()
        cls.requests = {}

        def bind(req):
            if "prepublication_check" in req.content:
                cls.requests[req.slot] = deepcopy(req.content)
            return scripted(req)

        with TemporaryDirectory() as tmp:
            cls.report, cls.calls = execute(Path(tmp), cls.plan, bind, workers=4)

    def test_scripted_extremes(self):
        reg = summarize(self.plan, self.report)["registered"]
        self.assertEqual(len(self.calls), 120)
        self.assertEqual(reg["primary"]["added"], 32)
        self.assertEqual(reg["primary"]["lost"], 16)
        self.assertEqual(reg["primary"]["substituted"], 16)
        self.assertEqual(reg["primary"]["two_sided_p"], sign_distribution(32, 0, 32)["two_sided_p"])
        self.assertEqual((reg["opportunity"], reg["reversal"]), (16, 16))

    def test_same_request_except_assigned_fields(self):
        without_note, same_writer = {}, {}
        for r in self.report["rows"]:
            body = deepcopy(self.requests[r["slot"]])
            self.assertEqual(body["completion_checklist"], list(CHECKLIST))
            self.assertEqual(body["historical_facts"], [])
            self.assertEqual("saved_experience" in body, r["arm"] != "off")
            self.assertEqual(body["state"]["actions_left"], 16)
            self.assertEqual(body["prepublication_check"], "mismatch")
            twin = deepcopy(body)
            twin["current_catalog"].pop("current_view_contract")
            key = r["group"], r["width"], r["writer"]
            self.assertEqual(same_writer.setdefault(key, twin), twin)
            body.pop("saved_experience", None)
            self.assertEqual(without_note.setdefault(r["scene"], body), body)
        self.assertEqual((len(without_note), len(same_writer)), (32, 48))

    def test_refuse_missing_mixed_and_forged_routes(self):
        for field in ("writer", "group", "arm", "position", "commands", "outcome", "omit"):
            report = deepcopy(self.report)
            r = report["rows"][0]
            if field == "omit":
                report["rows"].pop()
            elif field == "commands":
                r[field] = ["publish"]
            elif field == "outcome":
                r[field]["work"] += 1
            else:
                r[field] = "foreign"
            with self.assertRaises(ValueError):
                summarize(self.plan, report)

    def test_no_eligible_pair_does_not_imply_null(self):
        report = deepcopy(self.report)
        for r in report["enrollment"]["rows"]:
            r.update(note=False, staged=False)
        report["enrollment"]["blocks"] = []
        report["enrollment"]["counts"]["eligible"] = 0
        report["rows"] = []
        self.assertIsNone(summarize(self.plan, report)["registered"])
