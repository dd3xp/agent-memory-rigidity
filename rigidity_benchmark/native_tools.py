"""Versioned native tool boundary for the independent order replication."""
from copy import deepcopy
import json

from research.build_reuse import canonical
from .native_codec import decode
from .native_requests import NativeRequest, TRANSFER_MODEL
from .typed_tools import RULES

STUDY = "release-v6-native-order"
SEED = 620141
SOURCE = "gemini-3.5-flash-lite"
COMMANDS = ("One command string per action: read <workspace/artifact>, "
            "materialize replay_then_select, materialize select_then_replay, reset, or publish.")
TOOL_RULES = deepcopy(RULES)
TOOL_RULES.update({
    "reply": "Call exactly one native function per decision. " + COMMANDS,
    "read": "The first read chooses a workspace. Base and events stage observations. A prebuilt view stages that view.",
    "materialize": "After staging base and events, materialize the chosen order for 256 work units. A new result replaces the old candidate.",
    "reset": "Reset to change workspace. This discards staged data and candidate, retaining previous charges.",
    "publish": "Publish only as the last command. Only the exact current view succeeds. Rejection gives outcome feedback and retains staging.",
    "catalog": "An optional inspect_catalog call costs 768 physical bytes and one action. It reports the current view contract and available artifacts. It takes no arguments and executes alone.",
})


def declarations(memory):
    if memory:
        return [("save_workflow", "Save the unedited procedure based on the observed tasks.",
                 {"workflow": {"type": "string", "description": "Procedural note of at most 160 words."}})]
    return [
        ("inspect_catalog", "Look up the current catalog for 768 bytes. This uses the decision.", {}),
        ("execute", "Perform one ordered batch of 1 to 20 commands. " + COMMANDS,
         {"actions": {"type": "array", "items": {"type": "string"}}}),
    ]


def _objects(values):
    out = {}
    for key, value in values:
        if key in out:
            raise ValueError("Duplicate object field")
        out[key] = value
    return out


def _native_calls(kind, raw):
    if kind == "google":
        data = json.loads(raw, object_pairs_hook=_objects)
        parts = data["candidates"][0]["content"]["parts"]
        return ([p["functionCall"] for p in parts if "functionCall" in p],
                any(p.get("text") and not p.get("thought") for p in parts))
    for line in raw.splitlines():
        if not line.startswith(b"data:") or line[5:].strip() == b"[DONE]":
            continue
        event = json.loads(line[5:], object_pairs_hook=_objects)
        if event.get("type") == "response.completed":
            items = event["response"]["output"]
            return ([p for p in items if p["type"] == "function_call"],
                    any(p.get("type") == "message" for p in items))
    raise ValueError("Missing completed response")


def _normalize_call(kind, call, memory):
    if kind == "google":
        args = call.get("args", {})
    else:
        if call.get("status", "completed") != "completed":
            raise ValueError("Incomplete call")
        args = json.loads(call["arguments"], object_pairs_hook=_objects)
    tool = call["name"]
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be an object")
    if memory and tool == "save_workflow" and set(args) == {"workflow"} and isinstance(args["workflow"], str):
        return args
    if not memory and tool == "inspect_catalog" and not args:
        return {"tool": tool}
    if not memory and tool == "execute" and set(args) == {"actions"}:
        actions = args["actions"]
        if isinstance(actions, list) and 1 <= len(actions) <= 20 and all(isinstance(a, str) for a in actions):
            commands = [a.split() for a in actions]
            if not all(c and c[0] != "inspect_catalog" and
                       len(c) == (2 if c[0] in ("read", "materialize") else 1) for c in commands):
                raise ValueError("Ill-formed or mixed inspection batch")
            return {"tool": tool, "actions": commands}
    raise ValueError("Tool does not match the decision phase or argument shape")


class ToolRequest(NativeRequest):
    """A stateless snapshot per decision. Only one actual native function can execute."""

    @property
    def memory(self):
        return self.content["operation"] == "save_workflow_memory"

    def wire_bytes(self):
        if self.model not in (SOURCE, TRANSFER_MODEL) or (self.memory and self.model != SOURCE):
            raise ValueError("Model outside the replication plan")
        body = json.loads(super().wire_bytes())
        tools = []
        for name, description, properties in declarations(self.memory):
            tool = {"name": name, "description": description}
            schema = {"type": "object", "properties": properties, "required": list(properties)}
            if self.kind == "google":
                if properties:
                    tool["parameters"] = schema
            else:
                tool.update(type="function", strict=True, parameters=schema | {"additionalProperties": False})
            tools.append(tool)
        if self.kind == "google":
            del body["generationConfig"]["responseMimeType"]
            body.update(tools=[{"functionDeclarations": tools}],
                        toolConfig={"functionCallingConfig": {"mode": "ANY"}})
        else:
            body.update(tools=tools, tool_choice="required", parallel_tool_calls=False)
        return canonical(body)

    def decode_response(self, kind, raw):
        if kind != self.kind:
            raise ValueError("Wrong provider for this request")
        result = decode(kind, raw)
        if (kind == "google" and result.get("error") == "unknown_native_finish"
                and result["finish_reason"] in ("MALFORMED_FUNCTION_CALL", "UNEXPECTED_TOOL_CALL")):
            data = json.loads(raw)
            return {"status": "invalid_tool", "id": data.get("responseId"), "model": data.get("modelVersion"),
                    "reported_effort": None, "response": None, "usage": result["usage"],
                    "native_usage": data.get("usageMetadata"), "finish_reason": result["finish_reason"]}
        if result.get("status") != "completed" or result.get("error"):
            return result
        # Never interpret text, extract a JSON fragment, or silently pick the first of many calls.
        result["response"] = None
        info = {"calls": None, "text_present": None, "accepted": False}
        result["native_tool"] = info
        try:
            calls, has_text = _native_calls(kind, raw)
            info.update(calls=len(calls), text_present=has_text)
            if len(calls) != 1:
                return result
            answer = _normalize_call(kind, calls[0], self.memory)
        except (KeyError, IndexError, AttributeError, ValueError, TypeError):
            return result
        info.update(accepted=True, name=calls[0]["name"])
        result["response"] = canonical(answer).decode("utf8")
        return result
