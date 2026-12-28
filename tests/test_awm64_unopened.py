"""Tests use only synthetic jobs, an in-process sender and a simulated clock."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark.awm64_design import build
from rigidity_benchmark.awm64_join import reconcile
from rigidity_benchmark.awm64_unopened import boundary, run_once
from rigidity_benchmark.durable_native import InfrastructurePause
from tests.test_awm64_interrupted import Clock
from tests.test_awm64_join import ToySender, prior


class UnopenedTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = build("b"*64)
        with TemporaryDirectory() as tmp:
            cls.parent = prior(Path(tmp), cls.plan)
        cls.pin = boundary(cls.plan, cls.parent)

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.clock = Clock()
        self.clock.sleep(11)

    def run_child(self, callback, expected=None):
        return run_once(self.root, self.plan, self.parent, expected or self.pin,
                        route="https://fixture.invalid", key="fixture", sender=callback,
                        clock=self.clock, sleep=self.clock.sleep)

    def test_full_ledger_joins_without_touching_unknown(self):
        toy = ToySender("suffix", initial_retry=True)
        out = self.run_child(toy)
        self.assertEqual(out, dict(evaluations=1016, attempts=1017, parent_unknown=1, complete_batch=False))
        self.assertEqual(toy.n, 1017)
        result = reconcile(self.plan, self.parent, self.root)
        self.assertEqual(result["costs"]["physical_by_model"]["attempts"], 1153)
        self.assertEqual(result["panel"]["bounds"]["observed"], 1023)
        self.assertEqual({f.stem for f in (self.root/"requests").glob("*.body")},
                         set(self.parent.partition["unopened"]))
        with self.assertRaises(ValueError):
            self.run_child(toy)
        self.assertEqual(toy.n, 1017)

    def test_128_retries_then_no_extra_intent(self):
        calls = []

        def limit(url, body, *_):
            calls.append((url, body))
            return 429, {"Retry-After": "2"}, b"", None

        with self.assertRaises(InfrastructurePause):
            self.run_child(limit)
        # First attempt plus the remaining physical headroom.
        self.assertEqual(len(calls), 129)
        self.assertEqual(len(set(calls)), 1)
        self.assertEqual(len(list((self.root/"attempts").glob("*.started"))), 129)

    def test_do_not_retry_or_skip_over_another_unknown(self):
        calls = []

        def unknown(*args):
            calls.append(1)
            return None, {}, b"", "TimeoutError"

        with self.assertRaises(InfrastructurePause):
            self.run_child(unknown)
        with self.assertRaises(ValueError):
            self.run_child(unknown)
        self.assertEqual(calls, [1])
        self.assertFalse(list((self.root/"results").iterdir()))

    def test_wrong_initial_conditions_do_not_send(self):
        sender = ToySender("after")
        for k in ("ordered_inputs", "prior_answers", "physical_left", "binding"):
            other = deepcopy(self.pin)
            other[k] = None
            with self.assertRaises(ValueError):
                self.run_child(sender, other)
        self.clock = Clock()
        with self.assertRaises(ValueError):
            self.run_child(sender)
        self.assertEqual(sender.n, 0)
        self.assertFalse(list(self.root.iterdir()))

    def test_reused_response_stops_before_next_decision(self):
        sender = ToySender("before")
        with self.assertRaises(ValueError):
            self.run_child(sender)
        self.assertEqual(sender.n, 1)
        self.assertEqual(len(list((self.root/"results").iterdir())), 1)
        self.assertEqual(len(list((self.root/"suite/main31").iterdir())), 1)
