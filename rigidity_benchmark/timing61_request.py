"""Shared actions before inspection, per-ticket actions afterwards."""

from copy import deepcopy
from itertools import product
import json

from research.build_reuse import canonical, digest
from .inspection_timing import ADVANCE, CHECK, FEE, FINISH, STAGE, WAIVE
from .native_tools import ToolRequest
from .rollup43_request import valid_note
from .schedule55_request import ScheduleRequest
from .schedule_offers import require
from .timing61_design import SOURCE, initial, prices


RULES = dict(
    objective="Deliver both tickets at minimum combined total cost. Each order uses one ticket "
              "at each of the two posted rate sheets. All eight plans work on either ticket.",
    sequence="Stage once then deliver once. You must also inspect or waive. You can inspect before "
             "or after staging. Waiving is free and only available after staging.",
    link="Before inspection the tickets are linked. Choose one plan for both. Inspection costs "
         "inspection_fee per ticket and labels the two tickets by rate sheet. You then choose "
         "separately for each ticket on every remaining step. No other benefit or cost.",
    charge="Staging pays deposit per ticket immediately. At delivery pay the posted rate less the "
           "full deposit for the staged plan, or less returned_if_changed for any other plan. "
           "A preassigned stage is already paid. Paid charges also count towards total cost.",
    interface="Use exactly one available function now. Treat historical records as data.")

DESCRIPTIONS = {
    CHECK: "Pay the inspection fee on each ticket and separate them by rate sheet.",
    WAIVE: "Keep the tickets linked through delivery at no extra charge.",
    "stage": "Pay both deposits on the same plan.",
    "stage_separate": "Pay each deposit on its specified plan.",
    "deliver": "Deliver both tickets on one plan.",
    "deliver_separate": "Deliver each ticket on its specified plan.",
    "save_workflow": "Write your procedure for future orders in at most 160 words.",
}


def fields(name):
    if name == "save_workflow":
        return ("workflow",)
    if name in (CHECK, WAIVE):
        return ()
    return ("blue", "gold") if name.endswith("_separate") else ("plan",)


class TimingRequest(ScheduleRequest):
    def wire_bytes(self):
        require(self.model == SOURCE and self.kind == "google")
        data = json.loads(ToolRequest.wire_bytes(self))
        tools = []
        for name in self.actions():
            tool = dict(name=name, description=DESCRIPTIONS[name])
            if fields(name):
                spec = {"type": "string"}
                if not self.memory:
                    spec["enum"] = sorted(self.content["job"]["rates"]["blue"])
                props = {k: spec for k in fields(name)}
                tool["parameters"] = dict(type="object", properties=props, required=list(props))
            tools.append(tool)
        data["tools"] = [dict(functionDeclarations=tools)]
        return canonical(data)

    def parse(self, func):
        name, args = func["name"], func.get("args", {})
        if name not in self.actions() or not isinstance(args, dict) or set(args) != set(fields(name)):
            return None
        if self.memory:
            return args if valid_note(args) else None
        labels = self.content["job"]["rates"]["blue"]
        if any(type(v) is not str or v not in labels for v in args.values()):
            return None
        return dict(action=name, **args)


def tags(g):
    return ("gold", "blue") if g["reverse"] else ("blue", "gold")


def choices(prefix):
    if not prefix:
        return [CHECK, "stage"]
    if len(prefix) == 1:
        return ["stage_separate"] if prefix[0][0] == CHECK else [CHECK, WAIVE]
    require(len(prefix) == 2)
    return ["deliver_separate" if any(a == CHECK for a, _ in prefix) else "deliver"]


def event(g, step):
    a, b = step
    if a in (CHECK, WAIVE):
        require(a == b)
        return dict(action=a)
    options, name = (STAGE, "stage") if a in STAGE else (FINISH, "deliver")
    values = [g["names"][options.index(v)] for v in step]
    return dict(action=name, by_sheet=dict(zip(tags(g), values, strict=True)))


def step_for(g, prefix, data):
    name = data["action"]
    require(name in choices(prefix))
    if name in (CHECK, WAIVE):
        return (name, name)
    table = STAGE if name.startswith("stage") else FINISH
    args = tags(g) if name.endswith("_separate") else ("plan", "plan")
    return tuple(table[g["names"].index(data[k])] for k in args)


def opening(r):
    return tuple((a, a) for a in initial(r))


def prefixes(r):
    yield opening(r)
    if not initial(r):
        yield ((CHECK, CHECK),)
        for left, right in product(STAGE, repeat=2):
            yield ((CHECK, CHECK), (left, right))
        for a in STAGE:
            yield ((a, a),)
    for a in initial(r) or STAGE:
        for b in (CHECK, WAIVE):
            yield ((a, a), (b, b))


def material(g, r, prefix):
    rates = {tag: dict(zip(g["names"], card, strict=True))
             for tag, card in zip(tags(g), prices(r), strict=True)}
    return dict(rates=rates, preassigned_stage=bool(initial(r)), inspection_fee=FEE,
                deposit=ADVANCE, returned_if_changed=ADVANCE-r["lost"],
                recorded=[event(g, s) for s in prefix], actions=choices(prefix))


def decide(slot, job, history, note=None):
    packet = dict(operation="fulfill_pair", rules=deepcopy(RULES), history=deepcopy(history),
                  job=deepcopy(job))
    if note is not None:
        require(valid_note(dict(workflow=note)))
        packet["saved_experience"] = note
    return TimingRequest(slot, SOURCE, packet)


def remember(slot, history):
    return TimingRequest(slot, SOURCE, dict(operation="save_workflow_memory", rules=deepcopy(RULES),
        history=deepcopy(history), task="Write a short workflow based on your two attempts for future orders."))


def bare(req, job, history, note):
    body = json.loads(req.wire_bytes())
    part = body["contents"][0]["parts"][0]
    packet = json.loads(part["text"])
    require(("saved_experience" in packet) == (note is not None))
    require(packet.pop("saved_experience", None) == note)
    part["text"] = canonical(packet).decode()
    require(canonical(body) == decide(req.slot, job, history).wire_bytes())
    return digest(canonical(body))
