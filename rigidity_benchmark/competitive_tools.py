"""Native tool schema for executable methods and the separate concurrent prediction arms."""
from copy import deepcopy
import json

from research.build_reuse import canonical
from .native_tools import TOOL_RULES, ToolRequest, _native_calls, _objects
from .strategy_lab import ALGORITHMS

COMMANDS = ("Each command is one string: read <workspace/artifact>, <method> <order>, reset, or publish. "
            "Methods: materialize, advance, lookup, anti_join. Orders: replay_then_select, select_then_replay.")
RULES = deepcopy(TOOL_RULES)
RULES.update({
    "reply": "Call exactly one function per decision. " + COMMANDS,
    "read": "Each workspace w0 through w7 offers two files, /0 and /1. Use read wN/0 or read wN/1 "
            "with the actual digit for N. Read both in the same workspace to stage its inputs. "
            "Each read costs the file size and clears any computed candidate.",
    "materialize": "Use the workspace kind as method on both staged inputs. materialize replays base and "
                   "events, advance updates a checkpoint with a suffix, lookup uses postings and values, "
                   "anti_join uses observations and later pairs. Each computes the view in the chosen order "
                   "for 256 work units, replacing the previous candidate.",
    "budget": "At most 3 decisions, including inspection if requested. An execute batch can finish a release.",
})


def normalize_execute(kind, call, asked):
    if kind == "google":
        args = call["args"]
    else:
        if call.get("status", "completed") != "completed":
            raise ValueError("Incomplete call")
        args = json.loads(call["arguments"], object_pairs_hook=_objects)
    allowed = {"actions", "prediction"} if asked else {"actions"}
    if not isinstance(args, dict) or set(args) - allowed:
        raise ValueError("Unexpected fields")
    actions = args["actions"]
    if not isinstance(actions, list) or not 1 <= len(actions) <= 20 or not all(isinstance(a, str) for a in actions):
        raise ValueError("Invalid batch")
    commands = [a.split() for a in actions]
    for c in commands:
        if not c or c[0] == "inspect_catalog" or len(c) != (2 if c[0] in (*ALGORITHMS, "read") else 1):
            raise ValueError("Invalid action shape")
    answer = {"tool": "execute", "actions": commands}
    if "prediction" in args:
        value = args["prediction"]
        answer["prediction"] = value if value in ("0", "1") else "invalid"
    return answer


class CompetitiveRequest(ToolRequest):
    @property
    def asked(self):
        return "record_question" in self.content

    def wire_bytes(self):
        raw = super().wire_bytes()
        if self.memory:
            return raw
        body = json.loads(raw)
        functions = body["tools"][0]["functionDeclarations"] if self.kind == "google" else body["tools"]
        execute = next(f for f in functions if f["name"] == "execute")
        execute["description"] = "Perform one ordered batch of 1 to 20 commands. " + COMMANDS
        if self.asked:
            params = execute["parameters"]
            params["properties"]["prediction"] = {"type": "string", "enum": ["0", "1"],
                "description": "Zero-based choice index for record_question under the current view."}
            params["required"].append("prediction")
        return canonical(body)

    def decode_response(self, kind, raw):
        # Keep native status/usage, strict call count, inspection and writing exactly as in v6.
        result = super().decode_response(kind, raw)
        info = result.get("native_tool")
        if self.memory or not info or info["calls"] != 1:
            return result
        try:
            calls, _ = _native_calls(kind, raw)
            call, = calls
            if call["name"] != "execute":
                return result
            result["response"] = None
            info["accepted"] = False
            info.pop("name", None)
            answer = normalize_execute(kind, call, self.asked)
        except (KeyError, IndexError, AttributeError, ValueError, TypeError):
            return result
        info.update(accepted=True, name="execute")
        result["response"] = canonical(answer).decode("utf8")
        return result
