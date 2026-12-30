"""Stateless native requests and action execution. Costs use only the observable job."""
import json

from research.build_reuse import canonical
from .awm64_memory import declaration, record, valid_library
from .native_requests import NativeRequest, SOURCE_MODELS
from .native_tools import ToolRequest, _native_calls, _objects
from .price44_request import parse, submit, valid_note
from .schedule_offers import require
from .structure72_design import MODELS, obeys, units

TOOLS = {"route": "send_route", "schedule": "run_schedule", "rollup": "publish_rollup"}
TASK = {
    "route": {
        "job": "Route a parcel from S to T. Visit one hub in each of the four layers in order.",
        "acceptance": "Each listed arc is [from, to, toll]. Only listed directed arcs exist. "
                      "All five legs must exist, including the first and last.",
        "action": "Call send_route once. Give the four intermediate hub IDs in order, excluding S and T.",
    },
    "schedule": {
        "job": "Schedule all five jobs on one machine, exactly one per time slot, with no repeats.",
        "acceptance": "Each listed offer is [slot, job, fee]. Only listed assignments are available. "
                      "For every [u, v] in before, job u must run earlier than job v.",
        "action": "Call run_schedule once. Give the five job IDs in order from slot 1 through slot 5.",
    },
}
PRICE = ("First deliver a valid plan. Among valid plans minimize the sum of all five charges. "
         "Any valid plan delivers. Listed charges apply even on rejected plans. No second submission.")


def request_content(domain, spec, previous=None):
    if domain == "rollup":
        return submit("", spec, previous=previous).content
    packet = dict(operation=TOOLS[domain], rules=dict(**TASK[domain], price=PRICE), job=spec)
    if previous is not None:
        packet["previous_receipt"] = previous
    return packet


def schema(operation):
    if operation in ("send_route", "run_schedule"):
        return dict(name=operation, description=TASK["route" if operation == "send_route" else "schedule"]["action"],
                    parameters=record(order=dict(type="array", items=dict(type="string"))))
    require(operation in ("save_workflow_memory", "induce_workflows", "publish_rollup"))
    return declaration(operation == "induce_workflows", operation == "save_workflow_memory")


def strict(value):
    if value["type"] == "object":
        value["additionalProperties"] = False
        for v in value["properties"].values():
            strict(v)
    if value["type"] == "array":
        strict(value["items"])


def valid(tool, args):
    if tool == "save_workflow":
        return valid_note(args)
    if tool == "save_workflows":
        return valid_library(args)
    if tool == "publish_rollup":
        parse(args)
        return True
    return (isinstance(args, dict) and set(args) == {"order"} and
            isinstance(args["order"], list) and len(args["order"]) == (4 if tool == "send_route" else 5)
            and all(isinstance(x, str) and len(x) == 1 and x in "ABCDEFGHIJKL" for x in args["order"]))


class Request(ToolRequest):
    @property
    def kind(self):
        require(self.model in MODELS.values())
        return "google" if self.model in SOURCE_MODELS else "responses"

    def wire_bytes(self):
        body = json.loads(NativeRequest.wire_bytes(self))
        fn = schema(self.content["operation"])
        if self.kind == "google":
            del body["generationConfig"]["responseMimeType"]
            body.update(tools=[dict(functionDeclarations=[fn])],
                        toolConfig=dict(functionCallingConfig=dict(mode="ANY")))
        else:
            strict(fn["parameters"])
            body.update(tools=[dict(**fn, type="function", strict=True)], tool_choice="required",
                        parallel_tool_calls=False)
        return canonical(body)

    def decode_response(self, kind, raw):
        result = super().decode_response(kind, raw)
        info = result.get("native_tool")
        if info is None:
            return result
        info.update(accepted=False)
        info.pop("name", None)
        result["response"] = None
        if info["calls"] != 1 or info["text_present"]:
            return result
        try:
            (call,), _ = _native_calls(kind, raw)
            tool = schema(self.content["operation"])["name"]
            if call["name"] != tool or call.get("status", "completed") != "completed":
                return result
            args = call["args"] if kind == "google" else json.loads(call["arguments"], object_pairs_hook=_objects)
            if valid(tool, args):
                result["response"] = canonical(args).decode()
                info.update(name=tool, accepted=True)
        except (ValueError, TypeError, AttributeError, KeyError, IndexError):
            pass
        return result


def execute(domain, spec, args, status):
    require(domain in TASK and status in ("completed", "blocked", "output_limit", "invalid_tool"))
    if status != "completed" or not valid(TOOLS[domain], args):
        return dict(plan=None, delivered=False, charges=[], cost=None, totals=None,
                    status="invalid" if status in ("completed", "invalid_tool") else status)
    plan = "".join(args["order"])
    prices = {(u, v): fee for u, v, fee in spec["arcs" if domain == "route" else "offers"]}
    charges = [prices.get(k) for k in units(domain, plan)]
    if domain == "route":
        legal = all(v in layer for v, layer in zip(plan, spec["layers"], strict=True))
    else:
        legal = sorted(plan) == sorted(spec["jobs"]) and obeys(plan, spec["before"])
    return dict(plan=plan, delivered=legal and None not in charges, charges=charges,
                cost=sum(v for v in charges if v is not None), totals=dict(available=charges.count(None) == 0),
                status="submitted")
