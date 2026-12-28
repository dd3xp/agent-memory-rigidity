"""No route access. Construct the interruption with local functions and a fake clock."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.build_reuse import canonical
from rigidity_benchmark import awm64_design as design
from rigidity_benchmark import awm64_trial as trial
from rigidity_benchmark.awm64_interrupted import _rebuild_main, reconstruct, schedule
from rigidity_benchmark.awm64_ledger import ReadOnlyLedger
from rigidity_benchmark.durable_native import DurableNative, InfrastructurePause
from tests.test_awm64 import fake_sender


class Clock:
    def __init__(self):
        self.seconds = 1_700_000_000

    def __call__(self):
        return self.seconds

    def sleep(self, seconds):
        self.seconds += seconds


def simulate_timeout(root, plan, lane, prefix, sender=fake_sender):
    pool = {s: x for s, x in design.allowed_slots(plan).items() if x["lane"] == lane}
    wanted = list(schedule(plan[lane]))[prefix][1]["slot"] if prefix is not None else None
    timer = Clock()

    class Fixture(DurableNative):
        def __call__(self, req):
            if req.slot == wanted:
                self.sender = lambda *_: (None, {}, b"", "TimeoutError")
            return super().__call__(req)

    return Fixture(root, pool, {"google": "https://fixture.invalid"}, {"google": "fixture"},
                   sender=sender, clock=timer, sleeper=timer.sleep)


class InterruptedLedgerTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = design.build("a" * 64)
        cls.lane = "main31"

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.group = self.plan[self.lane][0]
        self.slot = self.group["practice"][0]

    def learn(self, sender=fake_sender):
        adapter = simulate_timeout(self.root, self.plan, self.lane, None, sender)
        return trial.learn(self.group, design.MODELS[self.lane], adapter, [])

    def replay_learning(self):
        ledger = ReadOnlyLedger(self.root, self.plan)
        return trial.learn(self.group, design.MODELS[self.lane], lambda r: ledger.read(self.lane, r), [])

    def test_known_error_counts_and_wake_time(self):
        sends = []

        def sender(*args):
            sends.append(args[1])
            if len(sends) == 1:
                return 429, {"Retry-After": "3"}, b"", None
            return fake_sender(*args)

        self.assertEqual(self.learn(sender), self.replay_learning())
        self.assertEqual(sends[0], sends[1])
        path = self.root / "attempts" / (self.slot + ".attempt-1.json")
        data = json.loads(path.read_bytes())
        data["retry_at_unix"] -= 1
        path.write_bytes(canonical(data) + b"\n")
        with self.assertRaisesRegex(ValueError, "retry time"):
            self.replay_learning()

    def test_cannot_rebind_or_reinterpret_receipts(self):
        self.learn()
        attempt = "attempts/" + self.slot + ".attempt-1"
        for name, key in [(attempt + ".started", "ordinal"), (attempt + ".json", "raw_response"),
                          (attempt + ".json", "provider"), ("requests/" + self.slot + ".json", "block"),
                          ("results/" + self.slot + ".json", "receipt_paths")]:
            path = self.root / name
            original = path.read_bytes()
            record = json.loads(original)
            record[key] = ["foreign"]
            path.write_bytes(canonical(record) + b"\n")
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.replay_learning()
            path.write_bytes(original)

    def test_timeout_cost_and_negative_space(self):
        adapter = simulate_timeout(self.root, self.plan, self.lane, 1)
        groups = self.plan[self.lane]
        with self.assertRaises(InfrastructurePause):
            trial.lane_run(self.root / "suite", self.lane, groups, adapter)
        ledger = ReadOnlyLedger(self.root, self.plan)
        data, parts = _rebuild_main(ledger, self.lane, groups, 1)
        ledger.finish()
        self.assertEqual(len(parts["unopened"]), 1022)
        self.assertEqual(len(data["rows"]), 1)
        self.assertEqual(ledger.attempts[self.lane], len(data["audit"]) + 1)
        unknown, = parts["unknown"]
        self.assertIsNone(ledger.unresolved[unknown][0]["usage"]["input_tokens"])
        self.assertFalse((self.root / "suite" / self.lane / "complete.json").exists())
        extra = self.root / "attempts" / (parts["unopened"][-1] + ".attempt-1.started")
        extra.touch()
        with self.assertRaisesRegex(ValueError, "Unattributed"):
            ledger.finish()
        with self.assertRaisesRegex(ValueError, "Wrong timeout"):
            _rebuild_main(ReadOnlyLedger(self.root, self.plan), self.lane, groups, 0)

    def test_refuse_unsupported_boundaries(self):
        for timeouts in ({}, {"main31": True}, {"fee": 0}, {"main35": 1024}):
            with self.assertRaisesRegex(ValueError, "Unsupported interruption"):
                reconstruct(self.root, self.plan, timeouts=timeouts)
