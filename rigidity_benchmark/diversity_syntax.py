"""Unambiguous two-stream interface for both learning and transfer."""
from copy import deepcopy
import json
import re

from research.build_reuse import canonical
from .native_tools import SOURCE, _native_calls
from .selective_graph import METHODS, ORDER
from .split_tools import FINAL, SplitRequest, answer_for


def paired_order_alias(actions, left):
    """Return one bounded alternative only for a pipe between two literal order names.

    Keep the submitted batch, method and file operands intact. Do not repair other
    syntax, change sequencing, invent a publish or shorten an over-budget answer.
    """
    if not isinstance(actions, list) or not all(type(x) is str for x in actions):
        return None
    try:
        answer_for(FINAL, "execute", {"actions": actions}, left)
    except ValueError:
        pass
    else:
        return None
    alternate = []
    for raw in actions:
        match = re.fullmatch(r"(\S+)\s+(\w+)\s*\|\s*(\w+)", raw.strip())
        if match and match[1] in METHODS and match[2] in ORDER and match[3] in ORDER:
            alternate.append(" ".join(match.groups()))
        else:
            alternate.append(raw)
    try:
        result = answer_for(FINAL, "execute", {"actions": alternate}, left)
    except ValueError:
        return None
    return [" ".join(parts) for parts in result["actions"]]


SYNTAX = ("Both command forms are accepted. Use <method> <east_order> <west_order> "
          "or <method> <east_order>|<west_order>. The orders have identical meanings in both forms.")


class OrderRequest(SplitRequest):
    def wire_bytes(self):
        if self.kind != "google" or self.content["operation"] != FINAL:
            raise ValueError("Unexpected native decision")
        body = json.loads(super().wire_bytes())
        decl, = body["tools"][0]["functionDeclarations"]
        if decl["name"] != "execute":
            raise ValueError("Wrong tool name")
        decl["description"] += " " + SYNTAX
        return canonical(body)

    def decode_response(self, kind, raw):
        decoded = super().decode_response(kind, raw)
        native = decoded.get("native_tool") or {}
        if native:
            native["would_fail_strict"] = False
        if (self.content["operation"] != FINAL or kind != "google" or decoded.get("status") != "completed"
                or decoded.get("error") or decoded.get("response") is not None
                or native.get("calls") != 1 or native.get("accepted") is not False):
            return decoded
        try:
            calls, _ = _native_calls(kind, raw)
            call, = calls
            if call["name"] != "execute" or set(call["args"]) != {"actions"}:
                return decoded
            left = self.content["state"]["actions_left"]
            corrected = paired_order_alias(call["args"]["actions"], left)
            if corrected is None:
                return decoded
            answer = answer_for(FINAL, "execute", {"actions": corrected}, left)
        except (KeyError, TypeError, ValueError):
            return decoded
        native.update(accepted=True, name="execute", would_fail_strict=True)
        decoded["response"] = canonical(answer).decode("utf8")
        return decoded


def order_request(slot, content):
    fresh = deepcopy(content)
    fresh["rules"]["final"] += " " + SYNTAX
    return OrderRequest(slot, SOURCE, fresh)
