"""Exclusion checks on the producer intervention and its fixed reference endpoint."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.availability_state import AvailabilityGraph, measure
from rigidity_benchmark.incumbent_control import equal_menu
from rigidity_benchmark.producer_control import receipt_request
from rigidity_benchmark.producer_design import (
    ATTEMPT_CAP, BODY_BOUND, aliases, allowed_slots, arms, assignments, bounded_sender, plan,
)
from rigidity_benchmark.producer_score import label, randomization, summarize
from rigidity_benchmark.producer_state import masks, states
from rigidity_benchmark.producer_trial import execute
from rigidity_benchmark.selective_control import target_for
from rigidity_benchmark.split_learning_control import fixture
from rigidity_benchmark.split_release import build


class Producer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.design = plan()
        cls.g = next(g for g in cls.design["schedule"] if g["width"] == 4)
        p = assignments()[cls.g["owner"]-1]
        cls.old = p.lesson.orders
        cls.target = target_for(cls.old, "east")
        cls.menu = equal_menu(p.menu_seed, cls.g)
        task = build(Path(cls.temp.name), p.heldout, p.menu_seed, "distinct", 4, cls.target)
        cls.makers, cls.expired, cls.hashes = states(task, cls.old, cls.target, cls.g)
        cls.graph = AvailabilityGraph(cls.menu, cls.old, "east")
        cls.a, cls.b = task.case["anchor"], cls.g["alternative"]

    @classmethod
    def tearDownClass(cls):
        cls.graph.distance.cache_clear()
        cls.temp.cleanup()

    def route(self, site, order):
        return [f"read {site}/0", f"read {site}/1", " ".join((self.menu[site][0], *order))]

    def compare(self, commands, terminal="execute"):
        out = self.graph.evaluate(terminal, commands, False)
        for maker in ("a", "b"):
            self.assertEqual(out, measure(self.expired[maker], self.old, self.b, terminal, commands, self.hashes))
        return label(dict(goal="east", outcome=out))

    def test_balance(self):
        counts = Counter()
        for k in (1, 2, 3, 4):
            ids = [g["owner"] for g in self.design["schedule"] if g["width"] == k]
            self.assertEqual({(i-1) % 4 for i in ids}, set(range(4)))
            counts[k] = len(ids)
        self.assertEqual(counts[1], 8)
        self.assertEqual(sorted(counts[k] for k in (2, 3, 4)), [5, 5, 6])
        for g in self.design["schedule"]:
            self.assertEqual({(s["goal"], s["arm"]) for s in g["sequence"]},
                             {(k, arm) for k in g["goals"] for arm in arms(g["width"])})

    def test_aliases_and_position(self):
        places, names = Counter(), Counter()
        for person in assignments():
            ids = aliases(person.menu_seed, 2)
            alt, = set(ids)-{"materialize"}
            names[alt] += 1
            places[person.lesson.orders] += int(ids["materialize"] < ids[alt])
            for k in person.lesson.seeds:
                self.assertFalse(set(aliases(k+37, 1).values()).intersection(aliases(person.menu_seed, 4).values()))
        self.assertEqual(sorted(names.values()), [2, 3, 3])
        self.assertEqual(list(places.values()), [1]*4)

    def test_input_isolation(self):
        for text in (None, "Earlier steps"):
            a = receipt_request(self.makers["a"], "one", [], text)
            b = receipt_request(self.makers["b"], "two", [], text)
            self.assertEqual(masks(a, text, self.a)[0], masks(b, text, self.b)[0])
            self.assertNotEqual(a.sha256, b.sha256)
            with self.assertRaises(ValueError):
                masks(b, text, self.a)
            b.content["actual_tool_receipts"][0]["charged"] += 1
            with self.assertRaises(ValueError):
                masks(b, text, self.b)

    def test_reference_fixed_under_relabeling(self):
        for k in self.menu:
            z = self.compare(self.route(k, self.old)+["publish"])
            self.assertEqual(z["wrong_switch"], k != self.a)
            self.assertFalse(z["delivered"])
            self.assertTrue(z["obsolete"])

    def test_correcting_on_every_route(self):
        for k in self.menu:
            z = self.compare(self.route(k, self.target)+["publish"])
            self.assertTrue(z["delivered"])
            self.assertEqual(z["work"], 12288)
            self.assertFalse(z["wrong_switch"])

    def test_order_overwrite(self):
        first = self.route(self.b, self.old)
        z = self.compare(first+["reset"]+self.route(self.a, self.target)+["publish"])
        self.assertTrue(z["delivered"])
        self.assertFalse(z["different"])
        self.assertFalse(z["wrong_switch"])
        self.assertTrue(self.compare(self.route(self.a, self.target)+["reset"]+first+["publish"])["wrong_switch"])

    def test_omitted_or_wrong_side_is_not_old(self):
        self.assertFalse(self.compare(self.route(self.b, self.old))["wrong_switch"])
        self.assertFalse(self.compare(["publish"])["wrong_switch"])
        for terminal in ("invalid", "refusal", "output_limit"):
            self.assertFalse(self.compare(None, terminal)["wrong_switch"])
        wrong = target_for(self.old, "west")
        self.assertFalse(self.compare(self.route(self.b, wrong)+["publish"])["wrong_switch"])

    def test_last_slot(self):
        path = self.route(self.a, self.target)+["publish"]
        self.assertTrue(self.compare(["reset"]*12+path)["delivered"])
        with self.assertRaises(ValueError):
            measure(self.expired["b"], self.old, self.b, "execute", ["reset"]*13+path, self.hashes)

    def test_first_invalid_action_ends_trajectory(self):
        z = self.compare(["read unavailable"]+self.route(self.b, self.old)+["publish"])
        self.assertIsNone(z["final_method"])
        self.assertFalse(z["wrong_switch"])

    def test_exact(self):
        self.assertIsNone(randomization([])["two_sided_p"])
        self.assertFalse(randomization([-1]*7)["supports_increase"])
        self.assertEqual(randomization([1]*6+[0]*4)["two_sided_p"], 2/64)
        self.assertEqual(randomization([1,0,-1])["two_sided_p"], 1)
        self.assertTrue(randomization([1]*6)["supports_increase"])

    def test_locked_design(self):
        p = deepcopy(self.design)
        self.assertEqual(len(allowed_slots(p)), 264)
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
        body = receipt_request(self.makers["a"], "fixture", [], None).wire_bytes()
        self.assertEqual(json.loads(body)["generationConfig"]["maxOutputTokens"], 8192)
        for packet in (b" " * BODY_BOUND + body, body.replace(b"8192", b"8193")):
            with self.assertRaises(ValueError):
                guarded("", packet, "", "google")
        for _ in range(ATTEMPT_CAP):
            guarded("", body, "", "google")
        with self.assertRaises(RuntimeError):
            guarded("", body, "", "google")
        self.assertEqual(len(sent), ATTEMPT_CAP)
