"""No network. A reviewed refusal permits one same-byte retry after the server delay."""
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest

from rigidity_benchmark.durable_native import DurableNative, NativeArchive, InfrastructurePause
from rigidity_benchmark.structure72_request import Request
from rigidity_benchmark.stream_overload import reviewed_deadline

MODEL = "gpt-5.6-luna"


def stream(change=None):
    state = dict(id="receipt", model=MODEL, output=[], status="in_progress",
                 reasoning={"effort": "high"}, usage=None)
    error = dict(type="service_unavailable_error", code="server_is_overloaded",
                 headers={"retry-after": "365", "retry-after-ms": "365000"})
    events = [
        dict(type="response.created", response=state.copy()),
        dict(type="response.in_progress", response=state.copy()),
        dict(type="response.metadata", response_id=state["id"]),
        dict(type="error", error=error),
        dict(type="response.failed", response=dict(state, status="failed", error=error.copy())),
    ]
    if change:
        change(events)
    return b"".join(b"event: " + e["type"].encode() + b"\ndata: " +
                    json.dumps(dict(e, sequence_number=i)).encode() + b"\n\n" for i, e in enumerate(events))


class OverloadTest(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.req = Request("formal-0042", MODEL, {"operation": "run_schedule"})
        self.sent = []
        self.clock = 10000
        self.raw = stream().replace(b"event: error", b": keep-alive\n\nevent: error")
        self.name = self.req.slot + ".attempt-1"
        self.first = self.root / "attempts" / (self.name + ".json")

    def pause(self):
        def refuse(url, body, key, kind):
            self.sent.append(body)
            return 200, {"Content-Type": "text/event-stream"}, self.raw, None
        with self.assertRaises(InfrastructurePause):
            self.adapter(refuse)(self.req)
        self.assertEqual(len(self.sent), 1)
        self.meta = json.loads(self.first.read_bytes())

    def approve(self):
        (self.root / "reviewed-overloads-v1.json").write_text(
            json.dumps({self.name: sha256(self.first.read_bytes()).hexdigest()}), encoding="utf8")

    def sleep(self, n):
        self.clock += n

    def adapter(self, sender):
        return DurableNative(self.root, {self.req.slot: {"model": MODEL}}, {"responses": "https://example.invalid"},
                             {"responses": "synthetic"}, sender=sender, clock=lambda: self.clock, sleeper=self.sleep)

    def accept(self, url, body, key, kind):
        self.assertGreaterEqual(self.clock, 10366)
        self.sent.append(body)
        event = dict(type="response.completed", response=dict(id="second", model=MODEL,
                     reasoning={"effort": "high"}, output=[], status="completed"))
        return 200, {}, b"data: " + json.dumps(event).encode() + b"\n\n", None

    def test_exact_refusal_only_and_verified_replay(self):
        self.pause()
        original = self.first.read_bytes()
        with self.assertRaises(InfrastructurePause):
            self.adapter(self.accept)(self.req)
        self.approve()
        self.assertEqual(reviewed_deadline(self.root, self.meta), 10366)
        reply = self.adapter(self.accept)(self.req)
        self.assertEqual(reply, self.adapter(self.accept)(self.req))
        self.assertEqual(self.sent, [self.req.wire_bytes()] * 2)
        self.assertEqual(self.first.read_bytes(), original)
        self.assertEqual(len(reply.attempts), 2)
        self.assertIsNone(reply.attempts[0]["usage"]["input_tokens"])
        reader = NativeArchive(self.root)
        self.assertEqual(reader(self.req), reply)
        reader.complete()
        second = self.root / "attempts" / (self.req.slot + ".attempt-2.json")
        after = second.read_bytes()
        second.write_text(json.dumps(dict(json.loads(after), started_unix=10364)), encoding="utf8")
        with self.assertRaises(ValueError):
            NativeArchive(self.root)(self.req)
        second.write_bytes(after)
        (self.root / "reviewed-overloads-v1.json").unlink()
        with self.assertRaises(ValueError):
            NativeArchive(self.root)(self.req)

    def test_changed_body_intent_response_or_receipt_stops(self):
        self.pause()
        self.approve()
        for path in (self.first, self.first.with_suffix(".started"), self.first.with_suffix(".response"),
                     self.root / "requests" / (self.req.slot + ".body")):
            before = path.read_bytes()
            path.write_bytes(before + b"!")
            self.assertIsNone(reviewed_deadline(self.root, self.meta))
            path.write_bytes(before)

    def test_ambiguous_or_mismatched_events_block_even_with_review(self):
        for change in (
            lambda a: a.pop(),
            lambda a: a[-1].update(type="response.incomplete"),
            lambda a: a[-1]["response"].update(status="completed"),
            lambda a: a[-1]["response"].update(output=[{}]),
            lambda a: a[-1]["response"].update(usage={"output_tokens": 1}),
            lambda a: a[-1]["response"].update(id="other"),
            lambda a: a[-1]["response"].update(model="other"),
            lambda a: a[3]["error"].update(code="quota_exhausted"),
            lambda a: a[3]["error"]["headers"].update({"retry-after-ms": "99"}),
            lambda a: a.append(dict(type="response.completed", response={})),
        ):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as td:
                self.root = Path(td)
                self.sent = []
                self.first = self.root / "attempts" / (self.name + ".json")
                self.raw = stream(change)
                with self.assertRaises(InfrastructurePause):
                    self.adapter(lambda *args: (200, {"Content-Type": "text/event-stream"}, self.raw, None))(self.req)
                self.approve()
                with self.assertRaises(InfrastructurePause):
                    self.adapter(self.accept)(self.req)
                self.assertEqual(self.sent, [])


if __name__ == "__main__":
    unittest.main()
