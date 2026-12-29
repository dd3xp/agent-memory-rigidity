"""Use a fake clock and an injected synthetic sender. Never contact a service."""

from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.build_reuse import canonical, digest
from rigidity_benchmark import rollup_order_trial as trial
from rigidity_benchmark.durable_native import InfrastructurePause
from rigidity_benchmark.rollup_order_design import MODEL, candidate
from tests.test_awm64 import fake_sender
from tests.test_awm64_interrupted import Clock


def example():
    slots = [f"formal-{i:04}" for i in range(1153, 2505)]
    for v, n in [(65, 768), (66, 768), (67, 576), (68, 576)]:
        slots.extend(f"v{v}-formal-{i:04}" for i in range(1, n+1))
    calls = [dict(slot=s, model=MODEL, response_id="past-"+s, payload_sha256=digest(s.encode()))
             for s in slots]
    seed = "8"*64
    return trial.Inputs(candidate(seed, synthetic=True), seed, calls, Clock()()-1)


class Sender:
    def __init__(self, *, skip=False, first=None):
        self.wires = []
        self.skip = skip
        self.first = first

    def __call__(self, url, body, key, kind):
        self.wires.append(digest(body))
        if len(self.wires) == 1:
            return 503, {"Retry-After": "2"}, b"", None
        data = json.loads(fake_sender(url, body, key, kind)[2])
        if self.skip and len(self.wires) == 4:
            data["candidates"][0]["content"]["parts"][0]["functionCall"]["args"]["workflow"] = ""
        data["responseId"] = self.first or "fake-"+str(len(self.wires))
        return 200, {}, canonical(data), None


def simulate(root, source, binding, sender, route="https://fixture.invalid"):
    clock = Clock()
    result = trial.run_once(root, source, binding, route=route, key="fixture", sender=sender,
                            clock=clock, sleep=clock.sleep, synthetic=True)
    return result, clock()+1


class OrderTrial(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = example()
        cls.binding = trial.prepare(cls.source, synthetic=True).binding
        cls.sender = Sender()
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.root = Path(folder.name)
        cls.progress, cls.end = simulate(cls.root, cls.source, cls.binding, cls.sender)

    def audit(self):
        return trial.reconstruct(self.root, self.source, self.binding, closed_unix=self.end,
                                 synthetic=True)

    def test_learning_then_freeze_and_delivery(self):
        self.assertEqual(self.progress, dict(decisions=540, attempts=541, withheld=0))
        self.assertEqual(self.sender.wires[0], self.sender.wires[1])
        self.assertEqual(len(set(self.sender.wires)), 540)
        result = self.audit()
        self.assertEqual(result["private_transport"]["by_error"], {"http_503": 1})
        self.assertEqual(result["science"]["observed"], 432)
        self.assertEqual(result["science"]["primary"]["net"], 0)
        self.assertIsNone(result["science"]["primary"]["test"])
        self.assertEqual(result["science"]["procedure"]["prices"]["changed"]["cells"]
                         ["after"]["counts"]["old"], 36)

    def test_one_bad_note_skips_twelve_without_compacting(self):
        with TemporaryDirectory() as path:
            sender = Sender(skip=True)
            root = Path(path)
            result, end = simulate(root, self.source, self.binding, sender)
            self.assertEqual(result, dict(decisions=528, attempts=529, withheld=12))
            for row in self.source.plan["sequence"]:
                self.assertEqual((root/"results"/(row["slot"]+".json")).exists(), row["owner"] != 1)
            replay = trial.reconstruct(root, self.source, self.binding, closed_unix=end, synthetic=True)
            self.assertEqual(replay["science"]["no_workflow"], 1)
            self.assertEqual(replay["science"]["primary"]["planned_net_bounds"], [-1, 1])

    def test_no_reentry_or_unregistered_route(self):
        sender = Sender()
        with TemporaryDirectory() as folder:
            for root, route in [(self.root, "https://fixture.invalid"),
                                (Path(folder), "http://fixture.invalid"),
                                (Path(folder), "https://other.invalid")]:
                with self.assertRaises(ValueError):
                    simulate(root, self.source, self.binding, sender, route)
            with self.assertRaises(ValueError):
                simulate(Path(folder), self.source, dict(self.binding, slots=541), sender)
        with self.assertRaises(ValueError):
            trial.prepare(self.source)
        self.assertFalse(sender.wires)

    def test_previous_ids_rejected_during_acquisition(self):
        sender = Sender(first=self.source.previous_calls[-1]["response_id"])
        with TemporaryDirectory() as folder, self.assertRaisesRegex(ValueError, "Reused reply"):
            simulate(Path(folder), self.source, self.binding, sender)
        self.assertEqual(len(sender.wires), 2)
        with self.assertRaises(ValueError):
            trial.prepare(replace(self.source, previous_calls=self.source.previous_calls[:-1]),
                          synthetic=True)

    def test_reused_learning_payload_blocked_before_first_send(self):
        calls = list(self.source.previous_calls)
        calls[-1] = dict(calls[-1], payload_sha256=self.sender.wires[0])
        source = replace(self.source, previous_calls=calls)
        expected = trial.prepare(source, synthetic=True).binding
        sender = Sender()
        with TemporaryDirectory() as folder, self.assertRaisesRegex(ValueError, "repeated input"):
            simulate(Path(folder), source, expected, sender)
        self.assertFalse(sender.wires)

    def test_retry_budget_and_unknown_delivery(self):
        for i in range(541):
            self.assertTrue(trial._reserved(i+54, i))
            self.assertFalse(trial._reserved(i+55, i))
        for count, response in [(55, (429, {"Retry-After": "1"}, b"", None)),
                                (1, (None, {}, b"", "TimeoutError")),
                                (1, (503, {}, b"partial", "ConnectionResetError")),
                                (1, (200, {}, b"{", None))]:
            sent = []

            def limited(url, body, *args):
                sent.append(digest(body))
                return response

            with TemporaryDirectory() as folder, self.assertRaises(InfrastructurePause):
                simulate(Path(folder), self.source, self.binding, limited)
            self.assertEqual((len(sent), len(set(sent))), (count, 1))

    def test_evidence_reconstruction_keeps_practice_and_heldout_linked(self):
        folder = self.root/"suite"/trial.LANE
        for name in ("history-01.json", "freeze.json", "formal-0109.json"):
            path = folder/name
            original = path.read_bytes()
            try:
                path.write_bytes(b"{}\n")
                with self.assertRaises(ValueError):
                    self.audit()
            finally:
                path.write_bytes(original)
