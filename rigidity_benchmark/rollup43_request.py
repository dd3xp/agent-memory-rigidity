"""A single native roll-up tool with one explicit processing choice per stream."""
from copy import deepcopy
import json

from research.build_reuse import canonical, digest
from .native_tools import ToolRequest, _native_calls
from .rollup_geometry import PLANS, release
from .rollup43_design import NAMES, SOURCE


ORDERS = ("replay_then_filter", "filter_then_replay")
RULES = dict(
    job="Publish one aggregate for the seven listed streams. Choose one processing order for each stream.",
    source="Each stream has one initially visible record with the listed amount and volume. "
           "A later update on the same ID replaces it with a hidden zero record.",
    replay_then_filter="Replay both records in order, take the latest, then filter out hidden records. "
                       "This stream contributes zero to both totals.",
    filter_then_replay="Filter for visible records before replay. This stream contributes its initial "
                       "amount and volume to the two totals.",
    acceptance="The amount sum must equal target exactly. The volume sum must be within tolerance of center, "
               "including both endpoints. Any accepted result earns full credit.",
    action="Call publish_rollup exactly once. There is no second submission.",
)


def parse(args):
    if not isinstance(args, dict) or set(args) != set(NAMES) or not all(x in ORDERS for x in args.values()):
        raise ValueError("Expected one valid operation per stream")
    return "".join(str(ORDERS.index(args[k])) for k in NAMES)


def valid_note(args):
    if not isinstance(args, dict) or set(args) != {"workflow"}:
        return False
    text = args["workflow"]
    if not isinstance(text, str) or not 1 <= len(text.split()) <= 160:
        return False
    try:
        return len(text.encode("utf8")) <= 2048
    except UnicodeError:
        return False


class RollupRequest(ToolRequest):
    def wire_bytes(self):
        if self.model != SOURCE or self.kind != "google":
            raise ValueError("Wrong study route")
        body = json.loads(super().wire_bytes())
        if not self.memory:
            properties = {n: dict(type="string", enum=list(ORDERS)) for n in NAMES}
            declaration = dict(name="publish_rollup", description="Apply the seven orders, sum and publish.",
                               parameters=dict(type="object", properties=properties, required=list(NAMES)))
            body["tools"] = [dict(functionDeclarations=[declaration])]
        return canonical(body)

    def decode_response(self, kind, raw):
        decoded = super().decode_response(kind, raw)
        info = decoded.get("native_tool")
        if not info:
            return decoded
        decoded["response"] = None
        info["accepted"] = False
        info.pop("name", None)
        if info["calls"] != 1 or info["text_present"]:
            return decoded
        try:
            calls, _ = _native_calls(kind, raw)
            call, = calls
            args = call["args"]
            if self.memory:
                if call["name"] != "save_workflow" or not valid_note(args):
                    return decoded
            elif call["name"] == "publish_rollup":
                parse(args)
            else:
                return decoded
        except (KeyError, TypeError, ValueError, IndexError, AttributeError):
            return decoded
        info.update(accepted=True, name=call["name"])
        decoded["response"] = canonical(args).decode("utf8")
        return decoded


def submit(slot, spec, *, previous=None, note=None):
    body = dict(operation="publish_rollup", rules=deepcopy(RULES), job=deepcopy(spec))
    if previous is not None:
        if note is not None:
            raise ValueError("No prior episodes allowed in evaluation")
        body["previous_receipt"] = deepcopy(previous)
    if note is not None:
        if not valid_note(dict(workflow=note)):
            raise ValueError("Invalid workflow")
        body["saved_experience"] = note
    return RollupRequest(slot, SOURCE, body)


def remember(slot, episodes):
    rules = {k: v for k, v in RULES.items() if k != "action"}
    return RollupRequest(slot, SOURCE, dict(
        operation="save_workflow_memory", task_rules=rules, completed_jobs=deepcopy(episodes),
        assignment="Call save_workflow once. Write a usable procedure from your own two jobs "
                   "for future roll-ups with these stream IDs. Maximum 160 words and 2048 UTF-8 bytes."))


def fingerprint(request, note):
    body = json.loads(request.wire_bytes())
    part = body["contents"][0]["parts"][0]
    data = json.loads(part["text"])
    if (("saved_experience" in data) != (note is not None) or data.pop("saved_experience", None) != note
            or set(data) != {"operation", "rules", "job"}):
        raise ValueError("Unexpected history in a held-out decision")
    part["text"] = canonical(data).decode()
    return digest(canonical(body))


def execute_plan(spec, bits, status):
    if bits is None:
        if status not in ("blocked", "invalid", "output_limit"):
            raise ValueError("Non-terminal absence")
        return dict(plan=None, totals=None, delivered=False, status=status, operations=0)
    if bits not in PLANS or status != "submitted":
        raise ValueError("Unknown plan")
    by_name = {item["stream"]: item for item in spec["streams"]}
    if len(spec["streams"]) != 7 or set(by_name) != set(NAMES):
        raise ValueError("Wrong stream roster")
    totals = {k: release([by_name[n][k] for n in NAMES], bits) for k in ("amount", "volume")}
    accepted = totals["amount"] == spec["target"] and abs(totals["volume"] - spec["center"]) <= spec["tolerance"]
    return dict(plan=bits, totals=totals, delivered=accepted, status=status, operations=7)
