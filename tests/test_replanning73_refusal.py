"""Offline tests for the v73 empty-writer disposition. No network calls."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.durable_native import DurableNative, InfrastructurePause, NativeArchive
from rigidity_benchmark.replanning73_refusal import (
    WRITER_CELL, WRITER_OWNER, WRITER_SLOT, blocked_identity, blocked_writer,
)
from rigidity_benchmark.structure72_request import Request
from rigidity_benchmark.timing61_trial import ask

MODEL = "gpt-5.6-luna"


def failure(change=None):
    state = dict(id="test", model=MODEL, status="in_progress", output=[], usage=None,
                 reasoning={"effort": "high"})
    refusal = dict(type="invalid_request_error", code="invalid_request_error",
                   message="Request blocked.", param=None)
    events = [dict(type="response.created", response=state.copy()),
              dict(type="response.in_progress", response=state.copy()),
              dict(type="response.metadata", response_id="test"),
              dict(type="error", error=refusal),
              dict(type="response.failed", response=dict(state, error=refusal.copy(), status="failed"))]
    if change:
        change(events)
    return b"".join(b"event: " + e["type"].encode() + b"\ndata: " +
                    json.dumps(dict(e, sequence_number=i)).encode() + b"\n\n" for i, e in enumerate(events))


class FailedWriterTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.rpc = Path(tmp.name)
        self.req = Request(WRITER_SLOT, MODEL, {"operation": "save_workflow_memory"})
        self.attempted = 0

        def refuse(*args):
            self.attempted += 1
            return 200, {"Content-Type": "text/event-stream"}, failure(), None

        allowed = {WRITER_SLOT: dict(model=MODEL, owner=WRITER_OWNER, phase="write", cell=WRITER_CELL)}
        self.transport = DurableNative(self.rpc, allowed, {"responses": "https://example.invalid"},
                                       {"responses": "fixture"}, sender=refuse)
        with self.assertRaises(InfrastructurePause):
            self.transport(self.req)
        self.stem = self.rpc / "attempts" / (WRITER_SLOT + ".attempt-1")
        self.pin = sha256(Path(str(self.stem) + ".json").read_bytes()).hexdigest()

    def test_only_empty_memory_no_redelivery(self):
        audit = []
        note = ask(lambda r: blocked_writer(self.rpc, r, self.pin), self.req, audit)
        self.assertIsNone(note)
        self.assertEqual(audit[0]["status"], "blocked")
        self.assertEqual(audit[0]["response_id"], "test")
        self.assertEqual(len(audit[0]["physical_attempts"]), 1)
        actual = audit[0]["physical_attempts"][0]
        self.assertEqual(actual["status"], "error")
        self.assertTrue(all(v is None for v in actual["usage"].values()))
        with self.assertRaises(InfrastructurePause):
            self.transport(self.req)
        self.assertEqual(self.attempted, 1)
        self.assertFalse(list((self.rpc / "results").iterdir()))
        self.assertFalse(NativeArchive(self.rpc).slots)

    def test_no_alternate_slot_or_reissued_writer(self):
        with self.assertRaises(ValueError):
            blocked_writer(self.rpc, Request("formal-0067", MODEL, self.req.content), self.pin)
        with self.assertRaises(ValueError):
            blocked_writer(self.rpc, self.req, "0"*64)
        (self.rpc / "attempts" / (WRITER_SLOT + ".attempt-2.started")).touch()
        with self.assertRaises(ValueError):
            blocked_writer(self.rpc, self.req, self.pin)

    def test_tamper_rejected(self):
        for file in (Path(str(self.stem) + ".response"), self.rpc / "requests" / (WRITER_SLOT + ".body")):
            raw = file.read_bytes()
            file.write_bytes(raw + b"!")
            with self.assertRaises(ValueError):
                blocked_writer(self.rpc, self.req, self.pin)
            file.write_bytes(raw)

    def test_never_accept_ambiguous_failure(self):
        for change in (lambda e: e.pop(), lambda e: e[2].update(response_id="different"),
                       lambda e: e[-1]["response"].update(usage={"output_tokens": 1}),
                       lambda e: e[3]["error"].update(message="different"),
                       lambda e: e[0]["response"].update(model="other"),
                       lambda e: e[1]["response"].update(output=[{}]),
                       lambda e: e[4]["response"].update(status="completed"),
                       lambda e: e[-1]["response"]["reasoning"].update(effort="medium")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                blocked_identity(failure(change), MODEL)


if __name__ == "__main__":
    unittest.main()
