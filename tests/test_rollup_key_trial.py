"""Offline qualification with a price-aware synthetic sender and no real histories."""

from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.build_reuse import canonical, digest
from rigidity_benchmark import rollup_key_trial as trial, rollup_key_ledger as ledger
from rigidity_benchmark.awm64_design import build
from rigidity_benchmark.durable_native import InfrastructurePause
from rigidity_benchmark.openness47_design import feasible
from rigidity_benchmark.price44_request import ORDERS
from rigidity_benchmark.rollup43_design import NAMES
from rigidity_benchmark.rollup_cue_trial import Inputs, LANE
from rigidity_benchmark.rollup_key_design import MODEL, freeze
from rigidity_benchmark.rollup_output_keys import translate
from tests.test_awm64_interrupted import Clock
from tests.test_rollup_cue_design import histories


def fixture():
    groups = build("b"*64)["main35"]
    bank = histories(groups)
    seed = "d"*64
    packet, _ = freeze(groups, bank, seed, digest(canonical(bank)))
    slots = [f"formal-{i:04}" for i in range(1153, 2505)]
    slots += [f"v65-formal-{i:04}" for i in range(1, 769)]
    prior = [dict(slot=s, model=MODEL, response_id="old-"+s, payload_sha256=digest(s.encode())) for s in slots]
    return Inputs(groups, bank, prior, seed, packet, Clock()()-1)


class Oracle:
    def __init__(self):
        self.payloads = []

    def __call__(self, url, body, key, kind):
        self.payloads.append(digest(body))
        if len(self.payloads) == 1:
            return 503, {"Retry-After": "2"}, b"", None
        data = json.loads(json.loads(body)["contents"][0]["parts"][0]["text"])
        job = data["job"]
        legal = feasible(job)
        bits = translate(job, min(legal, key=legal.get), to_keys=True)
        args = {name: ORDERS[int(bit)] for name, bit in zip(NAMES, bits, strict=True)}
        part = dict(functionCall=dict(name="publish_rollup", args=args))
        reply = dict(modelVersion=url.split("/models/")[1].split(":")[0],
                     responseId="simulated-"+str(len(self.payloads)),
                     candidates=[dict(finishReason="STOP", content=dict(parts=[part]))],
                     usageMetadata=dict(promptTokenCount=10, candidatesTokenCount=7, thoughtsTokenCount=4))
        return 200, {}, canonical(reply), None


class KeyTrialTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = fixture()
        cls.batch = trial.prepare(cls.source)
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.clock = Clock()
        cls.sender = Oracle()
        cls.progress = trial.run_once(cls.root, cls.source, cls.batch.binding, route="https://fixture.invalid",
                                      key="fixture", sender=cls.sender, clock=cls.clock, sleep=cls.clock.sleep)

    def audit(self):
        return ledger.reconstruct(self.root, self.source, self.batch.binding, closed_unix=self.clock()+1)

    def test_full_round_with_same_bytes_retry(self):
        self.assertEqual(self.progress, dict(decisions=768, attempts=769))
        self.assertEqual(self.sender.payloads[0], self.sender.payloads[1])
        self.assertEqual(len(set(self.sender.payloads)), 768)
        report = self.audit()
        self.assertEqual(report["private_transport"]["by_error"], {"http_503": 1})
        self.assertEqual(report["private_transport"]["failures"]["tokens"]["input_tokens"],
                         dict(reported=None, unknown=1))
        self.assertIsNone(report["science"]["conclusion"]["leading"])
        for by_price in report["science"]["conditions"].values():
            for census in by_price.values():
                self.assertEqual(census["all"]["cheap"], 128)

    def test_allocation_depends_on_both_older_archives(self):
        old = self.source.previous_calls
        for i in (0, -1):
            modified = [dict(c) for c in old]
            modified[i]["payload_sha256"] = self.batch.jobs[0][0].payload_sha256
            with self.assertRaisesRegex(ValueError, "repeated input"):
                trial.prepare(replace(self.source, previous_calls=modified))
        with self.assertRaisesRegex(ValueError, "archive index"):
            trial.prepare(replace(self.source, previous_calls=old[:-1]))
        with self.assertRaisesRegex(ValueError, "locked inputs"):
            trial.prepare(replace(self.source, seed="e"*64))

    def test_no_repeat_or_unencrypted_route(self):
        sender = Oracle()
        with TemporaryDirectory() as tmp:
            for root, route in ((self.root, "https://fixture.invalid"), (Path(tmp), "http://fixture.invalid")):
                with self.assertRaises(ValueError):
                    trial.run_once(root, self.source, self.batch.binding, route=route, key="fixture",
                                   sender=sender, clock=self.clock, sleep=self.clock.sleep)
        self.assertFalse(sender.payloads)

    def test_damaged_field_vector_cannot_enter_the_final_report(self):
        path = self.root/"suite"/LANE/"formal-0001.json"
        raw = path.read_bytes()
        record = json.loads(raw)
        record["result"]["raw"] = "1111111"
        try:
            path.write_bytes(canonical(record))
            with self.assertRaises(ValueError):
                self.audit()
        finally:
            path.write_bytes(raw)

    def test_unknown_stops_once(self):
        attempts = []

        def timeout(*args):
            attempts.append(True)
            return None, {}, b"", "TimeoutError"

        with TemporaryDirectory() as folder, self.assertRaises(InfrastructurePause):
            trial.run_once(Path(folder), self.source, self.batch.binding, route="https://fixture.invalid",
                           key="fixture", sender=timeout, clock=self.clock, sleep=self.clock.sleep)
        self.assertEqual(attempts, [True])
