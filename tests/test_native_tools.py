import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.build_reuse import canonical
from rigidity_benchmark.cross_model import prepare, run, scripted_adapter, allowed_slots
from rigidity_benchmark.durable_native import DurableNative, NativeArchive
from rigidity_benchmark.native_requests import TRANSFER_MODEL
from rigidity_benchmark.native_tools import ToolRequest, SOURCE, STUDY
from rigidity_benchmark.runner import Reply


def fixture(req, calls, text=False):
    if req.kind == "google":
        parts = [{"functionCall": {"name": name, "args": args}, "thoughtSignature": "opaque"}
                 for name, args in calls]
        if text:
            parts.insert(0, {"text": '{"tool":"execute","actions":[["publish"]]}'})
        return canonical({"modelVersion": req.model, "responseId": "id-" + req.slot,
                          "candidates": [{"finishReason": "STOP", "content": {"parts": parts}}]})
    items = [{"type": "function_call", "name": name, "arguments": json.dumps(args)} for name, args in calls]
    if text:
        items.append({"type": "message", "content": [{"type": "output_text", "text": "ignored"}]})
    return b"data: " + canonical({"type": "response.completed", "response": {
        "id": "id-" + req.slot, "model": req.model, "status": "completed",
        "output": items, "reasoning": {"effort": "high"}}}) + b"\n"


def simulated_provider(req):
    answer = json.loads(scripted_adapter(req).text)
    if req.memory:
        calls = [("save_workflow", answer)]
    elif answer["tool"] == "inspect_catalog":
        calls = [("inspect_catalog", {})]
    else:
        calls = [("execute", {"actions": [" ".join(a) for a in answer["actions"]]})]
    provider = req.decode_response(req.kind, fixture(req, calls))
    return Reply(req.model, provider["status"], provider["response"], response_id=provider["id"],
                 reported_effort=provider["reported_effort"])


class NativeToolTests(unittest.TestCase):
    def requests(self):
        return [ToolRequest("formal-001", m, {"operation": "semantic_release"}) for m in (SOURCE, TRANSFER_MODEL)]

    def test_wire_contracts_and_high(self):
        req, transfer = self.requests()
        gem = json.loads(req.wire_bytes())
        self.assertEqual(gem["toolConfig"]["functionCallingConfig"]["mode"], "ANY")
        self.assertNotIn("responseMimeType", gem["generationConfig"])
        self.assertEqual(gem["generationConfig"]["thinkingConfig"]["thinkingLevel"], "HIGH")
        self.assertEqual(gem["generationConfig"]["maxOutputTokens"], 8192)
        gpt = json.loads(transfer.wire_bytes())
        self.assertNotIn("max_output_tokens", gpt)
        self.assertFalse(gpt["parallel_tool_calls"])
        self.assertEqual(gpt["tool_choice"], "required")
        self.assertEqual(gpt["reasoning"]["effort"], "high")
        self.assertEqual([t["name"] for t in gpt["tools"]], ["inspect_catalog", "execute"])
        self.assertEqual(req.content_sha256, transfer.content_sha256)
        self.assertNotEqual(req.payload_sha256, transfer.payload_sha256)

    def test_never_execute_tail_or_choose_among_calls(self):
        inspect = ("inspect_catalog", {})
        act = ("execute", {"actions": ["publish"]})
        for req in self.requests():
            for calls in ([], [inspect, act], [act, act], [("inspect_catalog", act[1])],
                          [("execute", {"actions": ["read source/base", "inspect_catalog"]})],
                          [("execute", {"actions": ["read"]})], [("execute", {"actions": ["reset"] * 21})],
                          [("save_workflow", {"workflow": "out of phase"})]):
                parsed = req.decode_response(req.kind, fixture(req, calls, text=True))
                self.assertIsNone(parsed["response"])
                self.assertFalse(parsed["native_tool"]["accepted"])
            parsed = req.decode_response(req.kind, fixture(req, [inspect], text=True))
            self.assertEqual(json.loads(parsed["response"]), {"tool": "inspect_catalog"})
            self.assertTrue(parsed["native_tool"]["text_present"])

    def test_ordered_execution_uses_actual_parameters(self):
        for req in self.requests():
            args = {"actions": ["read source/base", "read source/events",
                                "materialize select_then_replay", "publish"]}
            result = req.decode_response(req.kind, fixture(req, [("execute", args)]))
            self.assertEqual(json.loads(result["response"])["actions"], [s.split() for s in args["actions"]])

    def test_owned_memory_not_rewritten_and_transfer_cannot_author(self):
        v = {"operation": "save_workflow_memory"}
        req = ToolRequest("formal-007", SOURCE, v)
        args = {"workflow": "  Keep spaces and punctuation.  "}
        self.assertEqual(json.loads(req.decode_response("google", fixture(req, [("save_workflow", args)]))["response"]), args)
        self.assertIsNone(req.decode_response("google", fixture(req, [("inspect_catalog", {})]))["response"])
        with self.assertRaises(ValueError):
            ToolRequest("formal-007", TRANSFER_MODEL, v).wire_bytes()

    def test_provider_malformed_is_charged_and_does_not_trigger_retry(self):
        req = self.requests()[0]
        raw = json.loads(fixture(req, []))
        raw["candidates"][0]["finishReason"] = "MALFORMED_FUNCTION_CALL"
        result = req.decode_response("google", canonical(raw))
        self.assertEqual(result["status"], "invalid_tool")
        self.assertNotIn("error", result)
        self.assertIsNone(result["usage"]["output_tokens"])

    def test_replay_reads_same_native_response_no_resend(self):
        for req in self.requests():
            with TemporaryDirectory() as d:
                sent = []
                def sender(url, data, key, kind):
                    sent.append(data)
                    return 200, {}, fixture(req, [("inspect_catalog", {})]), None
                live = DurableNative(d, {req.slot: {"model": req.model}},
                                     {req.kind: "https://example.invalid"}, {req.kind: "unused"}, sender=sender)
                reply = live(req)
                self.assertEqual(reply, live(req))
                archive = NativeArchive(d)
                self.assertEqual(archive(req), reply)
                archive.complete()
                self.assertEqual(sent, [req.wire_bytes()])

    def test_every_grid_cell_native_decoding_and_assignment(self):
        with TemporaryDirectory() as d:
            root = Path(d) / "fixture"
            plan = prepare(root, study=STUDY)
            self.assertEqual(plan["source_models"], [SOURCE])
            self.assertEqual(len(allowed_slots(plan)), 824)
            self.assertEqual({r["model"] for r in allowed_slots(plan).values()}, {SOURCE, TRANSFER_MODEL})
            result, audit = run(root, simulated_provider, scripted=True)
            self.assertEqual(result["study"], STUDY)
            self.assertEqual(result["physical_model_requests"], 0)
            self.assertEqual(sum(h["write"]["accepted"] for h in result["histories"]), 8)
            self.assertEqual(sum(t["result"]["exact"] for t in result["episodes"]), 256)
            self.assertEqual(len(audit), 552)
            self.assertEqual(result["exposure_checks"]["world_identical_native_request_pairs"], 128)
            self.assertEqual(result["exposure_checks"]["reader_and_world_identical_content_groups"], 64)
