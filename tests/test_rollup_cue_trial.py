"""Offline v65 qualification with synthetic histories, replies, and time."""

from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from research.build_reuse import canonical, digest
from rigidity_benchmark import rollup_cue_trial as trial
from rigidity_benchmark import rollup_cue_transport as transport
from rigidity_benchmark import rollup_cue_ledger as ledger
from rigidity_benchmark.awm64_design import build
from rigidity_benchmark.awm64_trial import heldout
from rigidity_benchmark.durable_native import InfrastructurePause
from rigidity_benchmark.rollup_cue_design import ARMS, MODEL, freeze
from tests.test_awm64_interrupted import Clock
from tests.test_awm64_join import ToySender
from tests.test_awm64_remaining import Response
from tests.test_rollup_cue_design import histories


def source_fixture():
    seed = "a"*64
    groups = build("b"*64)["main35"]
    bank = histories(groups)
    packet, _ = freeze(groups, bank, seed, digest(canonical(bank)))
    controls = {}
    for g, h in zip(groups, bank, strict=True):
        for row in g["sequence"]:
            if row["width"] == 2 and row["arm"] in ARMS:
                req, _ = heldout(g, h, row, MODEL)
                controls[req.slot] = req.payload_sha256
    prior = []
    for n in [*range(1153, 2305), *range(2305, 2505)]:
        slot = f"formal-{n:04}"
        prior.append(dict(slot=slot, model=MODEL, response_id="past-"+slot,
                          payload_sha256=controls.get(slot, digest(slot.encode()))))
    return trial.Inputs(groups, bank, prior, seed, packet, Clock()()-1)


def simulate(root, source, expected, sender, timer):
    return trial.run_once(root, source, expected, route="https://fixture.invalid", key="fixture",
                          sender=sender, clock=timer, sleep=timer.sleep)


class CueTrialTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = source_fixture()
        cls.batch = trial.prepare(cls.source)
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.timer = Clock()
        cls.sender = ToySender("current", initial_retry=True)
        cls.progress = simulate(cls.root, cls.source, cls.batch.binding, cls.sender, cls.timer)

    def replay(self, end=None):
        return ledger.reconstruct(self.root, self.source, self.batch.binding,
                                  closed_unix=self.timer()+1 if end is None else end)

    def adapter(self, sender, temp, timer):
        return trial._Sender(Path(temp), self.batch, "https://fixture.invalid", "fixture", sender,
                             timer, timer.sleep)

    def test_all_cells_reconstructed_and_no_cached_answers(self):
        self.assertEqual(self.progress, dict(decisions=768, attempts=769))
        self.assertEqual(self.timer() - Clock()(), 3)
        report = self.replay()
        self.assertEqual(self.sender.n, 769)
        costs = report["private_transport"]
        self.assertEqual(costs["by_error"], {"http_429": 1})
        self.assertEqual(costs["all_attempts"]["tokens"]["output_tokens"],
                         dict(reported=11*768, unknown=1))
        self.assertEqual(costs["failures"]["tokens"]["input_tokens"], dict(reported=None, unknown=1))
        scores = report["science"]
        self.assertEqual(scores["exact_patterns"]["facts"], dict(cheap=32))
        for arm in ("procedure", "awm_rule"):
            self.assertEqual(scores["exact_patterns"][arm], dict(letters=32))
            pair = scores["differences"][arm + "_vs_facts"]
            self.assertEqual((pair["bill_difference"], pair["joint_deliveries"]), (1536, 256))
        self.assertFalse(scores["name_screen_passed"])  # The rule example behaved identically.

    def test_receiver_fixed_model_and_bounded_time(self):
        origin = "https://fixture.invalid"
        for bad in ("http://fixture.invalid", "https://person@fixture.invalid", origin+"/other"):
            with self.assertRaises(ValueError):
                transport.receiver(bad)
        client = transport.receiver(origin)
        req = self.batch.jobs[0][0]
        with (patch.object(transport.request, "build_opener") as opener,
              patch.object(transport, "monotonic", Clock())):
            opener.return_value.open.return_value = Response(b"ok")
            for url in ("https://other.invalid"+req.path, origin+req.path.replace("3.5", "3.1")):
                with self.assertRaises(ValueError):
                    client(url, b"fixture", "fixture", "google")
            opener.assert_not_called()
            self.assertEqual(client(origin+req.path, req.wire_bytes(), "fixture", "google"),
                             (200, Response.headers, b"ok", None))
            opener.return_value.open.assert_called_once()
            args, kwargs = opener.return_value.open.call_args
            self.assertEqual(args[0].data, req.wire_bytes())
            self.assertEqual(kwargs["timeout"], 900)

    def test_root_may_not_be_reused(self):
        sender = ToySender("unused")
        with self.assertRaises(ValueError):
            simulate(self.root, self.source, self.batch.binding, sender, Clock())
        self.assertEqual(sender.n, 0)

    def test_wrong_release_or_source_stops_before_dispatch(self):
        sender = ToySender("unused")
        with TemporaryDirectory() as tmp:
            for s in (replace(self.source, released_unix=Clock()()),
                      replace(self.source, released_unix=self.source.released_unix-1)):
                with self.assertRaises(ValueError):
                    simulate(Path(tmp), s, self.batch.binding, sender, Clock())
            self.assertFalse(any(Path(tmp).iterdir()))
        self.assertEqual(sender.n, 0)

    def test_previous_control_bound_to_exact_owner_cell_and_arm(self):
        controls = {r["slot"] for g in self.source.groups for r in g["sequence"]
                    if r["width"] == 2 and r["arm"] in ARMS}
        prior = [c.copy() for c in self.source.previous_calls]
        a, b, *_ = [c for c in prior if c["slot"] in controls]
        a["payload_sha256"], b["payload_sha256"] = b["payload_sha256"], a["payload_sha256"]
        with self.assertRaisesRegex(ValueError, "control"):
            trial.prepare(replace(self.source, previous_calls=prior))

    def test_transformed_inputs_cannot_be_old_controls(self):
        prior = [c.copy() for c in self.source.previous_calls]
        prior[-1]["payload_sha256"] = next(req.payload_sha256 for req, _, cell, _ in self.batch.jobs
                                          if any(cell[1:]))
        with self.assertRaisesRegex(ValueError, "previously"):
            trial.prepare(replace(self.source, previous_calls=prior))

    def test_retry_costs_original_bytes_and_reserves_future_slots(self):
        for status in (429, 500, 502, 503, 504):
            with self.subTest(status=status), TemporaryDirectory() as tmp:
                attempts = []

                def limited(url, body, key, kind):
                    attempts.append(body)
                    return status, {"Retry-After": "1"}, b"", None

                timer = Clock()
                adapter = self.adapter(limited, tmp, timer)
                first = self.batch.jobs[0][0]
                with self.assertRaisesRegex(InfrastructurePause, "reserved"):
                    adapter(first)
                self.assertEqual(attempts, [first.wire_bytes()]*73)
                self.assertEqual(timer() - Clock()(), 72*2)
                self.assertEqual(len(list((Path(tmp)/"attempts").glob("*.started"))), 73)

    def test_unknowns_and_partial_http_errors_never_resend(self):
        for response in ((None, {}, b"", "TimeoutError"), (200, {}, b"{", None),
                         (503, {}, b"partial", "IncompleteRead"), (401, {}, b"error", None)):
            with self.subTest(response=response[0]), TemporaryDirectory() as tmp:
                adapter = self.adapter(lambda *args: response, tmp, Clock())
                with self.assertRaises(InfrastructurePause):
                    adapter(self.batch.jobs[0][0])
                self.assertEqual((adapter.spent, adapter.completed), (1, 0))
                self.assertEqual(len(list((Path(tmp)/"attempts").glob("*.started"))), 1)
                self.assertFalse(any((Path(tmp)/"results").iterdir()))

    def test_out_of_order_decision_and_changed_body(self):
        for req in (self.batch.jobs[1][0], replace(self.batch.jobs[0][0], content=self.batch.jobs[1][0].content)):
            with TemporaryDirectory() as tmp:
                adapter = self.adapter(ToySender("unused"), tmp, Clock())
                with self.assertRaises(ValueError):
                    adapter(req)
                self.assertEqual(adapter.spent, 0)

    def test_prior_and_within_batch_response_id_collisions(self):
        with TemporaryDirectory() as tmp:
            adapter = self.adapter(ToySender("same-"), tmp, Clock())
            seen = {"same-1"}
            with self.assertRaisesRegex(ValueError, "duplicated"):
                trial.evaluate(adapter, self.batch.jobs[0], seen)
        with TemporaryDirectory() as tmp:
            seen = set()
            adapter = self.adapter(ToySender("same-"), tmp, Clock())
            trial.evaluate(adapter, self.batch.jobs[0], seen)
            adapter.delegate = ToySender("same-")
            with self.assertRaisesRegex(ValueError, "duplicated"):
                trial.evaluate(adapter, self.batch.jobs[1], seen)

    def test_tampering_detected_before_scoring(self):
        slot = self.batch.jobs[0][0].slot
        changes = {f"requests/{slot}.body": lambda b: b+b" ",
                   f"attempts/{slot}.attempt-2.response": lambda b: b+b" ",
                   f"attempts/{slot}.attempt-1.json": lambda b: canonical(
                       dict(json.loads(b), network_error="TimeoutError"))+b"\n",
                   f"results/{slot}.json": lambda b: canonical(
                       dict(json.loads(b), utc="2100-01-01T00:00:00+00:00"))+b"\n",
                   f"suite/main35/{slot}.json": lambda b: canonical(
                       dict(json.loads(b), arm="other"))+b"\n"}
        with patch.object(ledger, "prepare", return_value=self.batch), patch.object(ledger, "aggregate") as score:
            for name, edit in changes.items():
                with self.subTest(name=name):
                    target = self.root/name
                    prior = target.read_bytes()
                    try:
                        target.write_bytes(edit(prior))
                        with self.assertRaises(ValueError):
                            self.replay()
                    finally:
                        target.write_bytes(prior)
            score.assert_not_called()

    def test_early_closure_rejected(self):
        with self.assertRaises(ValueError):
            self.replay(Clock()())
