"""Hold v37's decision content fixed across two native tool interfaces.

No transport is provided here. An assignment is an explicit input. Only the
four within-scene arm labels and the order of scenes can move within a block.
"""
from copy import deepcopy
from itertools import combinations
import json
from random import Random

from research.build_reuse import canonical, digest
from .checklist37_design import BODY_BOUND, CAP, SOURCE, assignment, check_plan
from .diversity_syntax import OrderRequest, SYNTAX, paired_order_alias
from .native_requests import TRANSFER_MODEL
from .native_tools import _native_calls, _objects
from .split_tools import FINAL, SplitRequest, answer_for


def roster(parent, order_seed, f_bits, o_bits):
    """Use fresh order and independent 32-bit checklist assignments. No new tasks."""
    check_plan(parent)
    for draw, size in ((order_seed, 64), (f_bits, 32), (o_bits, 32)):
        if type(draw) is not int or not 0 <= draw < 2**size:
            raise ValueError("Wrong assignment domain")
    rng, result = Random(order_seed), []
    for block, group in enumerate(parent["schedule"]):
        windows = [group["sequence"][i:i+4] for i in range(0, 32, 4)]
        rng.shuffle(windows)
        assigned = []
        for window, four in enumerate(windows, 1):
            scene = block * 8 + window - 1
            old = {item["arm"]: item for item in four}
            positions = rng.choice(tuple(combinations(range(4), 2)))
            arms = assignment(positions, (f_bits >> scene) & 1, (o_bits >> scene) & 1)
            for arm in arms:
                prev = old[arm]
                slot = 5001 + 32*block + len(assigned)
                assigned.append(dict(prev, slot=f"formal-{slot:04}", scene=scene, window=window,
                                     source_slot=prev["slot"], source_scene=prev["scene"]))
        result.append(dict(group, sequence=assigned))
    return deepcopy(result)


class ReaderRequest(SplitRequest):
    """Responses tool binding, including exactly the two accepted v37 spellings."""

    def wire_bytes(self):
        if self.model != TRANSFER_MODEL or self.kind != "responses" or self.content["operation"] != FINAL:
            raise ValueError("This adapter is limited to final transfer decisions")
        body = json.loads(super().wire_bytes())
        tool, = body["tools"]
        if tool["name"] != "execute":
            raise ValueError("Unexpected tool")
        tool["description"] += " " + SYNTAX
        return canonical(body)

    def decode_response(self, kind, raw):
        if self.model != TRANSFER_MODEL or kind != "responses" or self.content["operation"] != FINAL:
            raise ValueError("Unexpected provider or phase")
        decoded = super().decode_response(kind, raw)
        if decoded.get("error"):
            return decoded
        if decoded.get("status") not in ("completed", "output_limit"):
            raise ValueError("Unrecognized termination")
        # Both low-level parsers use the first completion. Never select one
        # of several conflicting terminal events or discard a later failure.
        terminals = []
        for line in raw.splitlines():
            if line.startswith(b"data:") and line[5:].strip() not in (b"", b"[DONE]"):
                event = json.loads(line[5:], object_pairs_hook=_objects)
                if event.get("type") in {"response.completed", "response.incomplete", "response.failed", "error"}:
                    terminals.append(event["type"])
        if len(terminals) != 1 or terminals[0] not in ("response.completed", "response.incomplete"):
            raise ValueError("Ambiguous terminal events")
        if (decoded.get("model") != TRANSFER_MODEL or decoded.get("reported_effort") != "high"
                or type((decoded.get("usage") or {}).get("output_tokens")) is not int
                or decoded["usage"]["output_tokens"] < 0):
            raise ValueError("Unverified response identity, effort or output budget")
        if decoded["status"] == "output_limit":
            decoded["response"] = None
            return decoded
        native = decoded["native_tool"]
        native["would_fail_strict"] = False
        if native["calls"] != 1 or native["accepted"] or decoded["response"] is not None:
            return decoded
        try:
            calls, _ = _native_calls(kind, raw)
            call, = calls
            if call["name"] != "execute" or call.get("status", "completed") != "completed":
                return decoded
            args = json.loads(call["arguments"], object_pairs_hook=_objects)
            if not isinstance(args, dict) or set(args) != {"actions"}:
                return decoded
            left = self.content["state"]["actions_left"]
            corrected = paired_order_alias(args["actions"], left)
            if corrected is None:
                return decoded
            answer = answer_for(FINAL, "execute", {"actions": corrected}, left)
        except (KeyError, TypeError, ValueError):
            return decoded
        native.update(accepted=True, name="execute", would_fail_strict=True)
        decoded["response"] = canonical(answer).decode("utf8")
        return decoded


def match(source, reader):
    """Verify the user, system, function, argument schema and provider-specific settings."""
    if (type(source) is not OrderRequest or source.model != SOURCE or type(reader) is not ReaderRequest
            or source.content_sha256 != reader.content_sha256):
        raise ValueError("Mixed source or content")
    before = json.loads(source.wire_bytes())
    wire = reader.wire_bytes()
    after = json.loads(wire)
    old, = before["tools"][0]["functionDeclarations"]
    new, = after["tools"]
    raw_text = before["contents"][0]["parts"][0]["text"]
    expected = dict(old, type="function", strict=True,
                    parameters=dict(old["parameters"], additionalProperties=False))
    if (len(wire) > BODY_BOUND or new != expected or old["name"] != "execute"
            or after["input"] != [dict(role="user", content=[dict(type="input_text", text=raw_text)])]
            or after["instructions"] != before["systemInstruction"]["parts"][0]["text"]
            or set(after) != {"input", "instructions", "model", "tools", "stream", "store", "reasoning",
                              "tool_choice", "parallel_tool_calls"}
            or after["model"] != TRANSFER_MODEL or after["tool_choice"] != "required"
            or after["parallel_tool_calls"] is not False or after["store"] is not False
            or after["stream"] is not True or after["reasoning"] != dict(effort="high")
            or before["generationConfig"]["thinkingConfig"]["thinkingLevel"] != "HIGH"
            or before["generationConfig"]["maxOutputTokens"] != 8192
            or before["toolConfig"]["functionCallingConfig"]["mode"] != "ANY"):
        raise ValueError("Decision content, tool or budget drift")


def bind_reader(parent, sources, draws):
    """Bind all decisions to the original materials without using any evaluation output."""
    scheduled = roster(parent, **draws)
    index = {row["source_slot"]: row["slot"] for g in scheduled for row in g["sequence"]}
    if set(sources) != set(index) or len(index) != CAP or len(set(index.values())) != CAP:
        raise ValueError("All original and new slots must be paired exactly once")
    by_slot, seen = {}, set()
    for old, slot in index.items():
        request = sources[old]
        if request.slot != old:
            raise ValueError("Wrong source identity")
        reader = ReaderRequest(slot, TRANSFER_MODEL, deepcopy(request.content))
        match(request, reader)
        seen.add(digest(reader.wire_bytes()))
        by_slot[slot] = reader
    if len(seen) != CAP:
        raise ValueError("Reused transfer item")
    return scheduled, by_slot
