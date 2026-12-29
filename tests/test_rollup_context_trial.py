"""Run the v68 episode study on invented notes and a local, price-aware sender."""

from collections import Counter
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.build_reuse import canonical, digest
from rigidity_benchmark import rollup_context_trial as trial
from rigidity_benchmark.awm64_design import replica
from rigidity_benchmark.durable_native import InfrastructurePause
from rigidity_benchmark.openness47_design import feasible
from rigidity_benchmark.price44_request import ORDERS
from rigidity_benchmark.rollup43_design import NAMES
from rigidity_benchmark.rollup_cue_trial import Inputs, LANE
from rigidity_benchmark.rollup_context_design import MODEL, allocate, assignment, freeze, check_move
from tests.test_awm64_interrupted import Clock
from tests.test_rollup_workflow_tag import body as decode, sample


def fixture():
    groups = [dict(g, pick=0) for g in replica()["schedule"]]
    bank = [sample(g) for g in groups]
    seed = "d"*64
    packet, _ = freeze(groups, bank, seed, digest(canonical(bank)))
    slots = [f"formal-{i:04}" for i in range(1153, 2505)]
    slots.extend(f"v{v}-formal-{i:04}" for v in (65, 66) for i in range(1, 769))
    slots.extend(f"v67-formal-{i:04}" for i in range(1, 577))
    prior = [dict(slot=s, model=MODEL, response_id="old-"+s, payload_sha256=digest(s.encode())) for s in slots]
    return Inputs(groups, bank, prior, seed, packet, Clock()()-1)


class Oracle:
    def __init__(self):
        self.payloads = []

    def __call__(self, url, body, key, kind):
        self.payloads.append(digest(body))
        if len(self.payloads) == 1:
            return 503, {"Retry-After": "2"}, b"", None
        legal = feasible(decode(body)["job"])
        bits = min(legal, key=legal.get)
        args = {name: ORDERS[int(bit)] for name, bit in zip(NAMES, bits, strict=True)}
        part = dict(functionCall=dict(name="publish_rollup", args=args))
        reply = dict(modelVersion=url.split("/models/")[1].split(":")[0],
                     responseId="fixture-"+str(len(self.payloads)),
                     candidates=[dict(finishReason="STOP", content=dict(parts=[part]))],
                     usageMetadata=dict(promptTokenCount=10, candidatesTokenCount=7, thoughtsTokenCount=4))
        return 200, {}, canonical(reply), None


class ContextTrialTest(TestCase):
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
        return trial.reconstruct(self.root, self.source, self.batch.binding, closed_unix=self.clock()+1)

    def test_balance(self):
        for i in range(25):
            seed = f"{i:064x}"
            rows = list(assignment(allocate(seed)))
            self.assertEqual(len(set((n, c, a) for _, n, c, a in rows)), 576)
            self.assertEqual(set(Counter((c, a) for _, _, c, a in rows).values()), {32})
            self.assertEqual(len({order for _, _, _, order in allocate(seed)}), 6)
        altered = list(allocate(self.source.seed))
        altered[0] = altered[1]
        with self.assertRaises(ValueError):
            list(assignment(altered))

    def test_same_exhibit_moves_without_changing_other_data(self):
        copies = {}
        for i in range(0, 576, 3):
            jobs = self.batch.jobs[i:i+3]
            wires = {c[1]: req.wire_bytes() for req, _, c, _ in jobs}
            raw = {k: decode(v) for k, v in wires.items()}
            (_, owner, _, arm) = jobs[0]
            hist = self.source.histories[owner-1]
            demo, = hist["notes"]["awm_rule"]["workflows"]
            duplicate = raw["early"]["historical_facts"].pop()
            self.assertEqual(duplicate, raw["near"]["saved_experience"].pop(0))
            self.assertEqual(copies.setdefault(owner, duplicate), duplicate)
            self.assertEqual(duplicate["copy_of_past_job"]["observation"], demo["observation"])
            self.assertNotIn("actions", duplicate["copy_of_past_job"])
            self.assertEqual(raw["compact"], raw["early"])
            self.assertEqual(raw["near"], raw["early"])
            self.assertEqual(len(raw["compact"]["historical_facts"]), 2)
            target = demo["actions"] if arm == "awm_rule" else hist["notes"][arm]
            self.assertEqual(raw["compact"]["saved_experience"], [dict(material=target)])
            self.assertEqual(Counter(wires["near"]), Counter(wires["early"]))
            check_move(wires, duplicate)
        with self.assertRaises(ValueError):
            check_move(dict(wires, near=wires["early"]), duplicate)
        with self.assertRaises(ValueError):
            check_move(dict(wires, near=wires["near"] + b" "), duplicate)

    def test_all_prices_with_one_recovery(self):
        self.assertEqual(self.progress, dict(decisions=576, attempts=577))
        self.assertEqual(self.sender.payloads[0], self.sender.payloads[1])
        self.assertEqual(len(set(self.sender.payloads)), 576)
        report = self.audit()
        self.assertEqual(report["private_transport"]["by_error"], {"http_503": 1})
        self.assertEqual(report["private_transport"]["failures"]["tokens"]["input_tokens"],
                         dict(reported=None, unknown=1))
        self.assertEqual(report["science"]["observed"], 576)
        for price, result in report["science"]["by_price"].items():
            expected = "old" if price == "stable" else "other"
            for arm in result["arms"].values():
                for panel in arm["layouts"].values():
                    self.assertEqual(panel["counts"][expected], 32)

    def test_reserve_survives_retry_exhaustion(self):
        for done in range(576):
            self.assertTrue(trial._reserved(done+54, done))
            self.assertFalse(trial._reserved(done+55, done))
        calls = []

        def limited(url, body, key, kind):
            calls.append(digest(body))
            return 429, {"Retry-After": "1"}, b"", None

        with TemporaryDirectory() as path, self.assertRaises(InfrastructurePause):
            clock = Clock()
            trial.run_once(Path(path), self.source, self.batch.binding, route="https://fixture.invalid",
                           key="fixture", sender=limited, clock=clock, sleep=clock.sleep)
        self.assertEqual(len(calls), 55)
        self.assertEqual(len(set(calls)), 1)

    def test_all_four_archives_matter(self):
        old = self.source.previous_calls
        for i in (0, 1352, 2120, 2888):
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

    def test_wrong_placement_prevents_acceptance(self):
        path = self.root/"suite"/LANE/"formal-0001.json"
        raw = path.read_bytes()
        record = json.loads(raw)
        record["cell"][1] = "wrong"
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
