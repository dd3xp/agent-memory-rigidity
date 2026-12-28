"""Two offline adaptations of Agent Workflow Memory (Wang et al., 2024)."""

import json

from research.build_reuse import canonical
from .awm64_design import MODELS
from .native_requests import NativeRequest
from .native_tools import ToolRequest, _native_calls, declarations
from .rollup43_request import NAMES, ORDERS, RollupRequest, parse
from .schedule_offers import require


def record(**properties):
    return dict(type="object", properties=properties, required=list(properties))


def declaration(induce, memory):
    if induce:
        text = dict(type="string")
        step = record(state=text, action=text)
        workflow = record(goal=text, steps=dict(type="array", items=step))
        return dict(name="save_workflows", description="Save the induced reusable workflows.",
                    parameters=record(workflows=dict(type="array", items=workflow)))
    if memory:
        (name, description, fields), = declarations(True)
        return dict(name=name, description=description, parameters=record(**fields))
    fields = {k: dict(type="string", enum=list(ORDERS)) for k in NAMES}
    return dict(name="publish_rollup", description="Apply the seven orders, sum and publish.",
                parameters=record(**fields))


def valid_library(args):
    if not isinstance(args, dict) or set(args) != {"workflows"}:
        return False
    workflows = args["workflows"]
    if not isinstance(workflows, list) or not workflows:
        return False
    fields = []
    for item in workflows:
        if not isinstance(item, dict) or set(item) != {"goal", "steps"}:
            return False
        fields.append(item["goal"])
        if not isinstance(item["steps"], list) or not item["steps"]:
            return False
        for step in item["steps"]:
            if not isinstance(step, dict) or set(step) != {"state", "action"}:
                return False
            fields.extend((step["state"], step["action"]))
    try:
        return (all(isinstance(x, str) and x.strip() for x in fields)
                and len(" ".join(fields).split()) <= 160 and len(canonical(args)) <= 2048)
    except UnicodeError:
        return False


class StudyRequest(RollupRequest):
    @property
    def induce(self):
        return self.content["operation"] == "induce_workflows"

    def wire_bytes(self):
        require(self.kind == "google" and self.model in MODELS.values())
        data = json.loads(NativeRequest.wire_bytes(self))
        del data["generationConfig"]["responseMimeType"]
        data.update(tools=[dict(functionDeclarations=[declaration(self.induce, self.memory)])],
                    toolConfig=dict(functionCallingConfig=dict(mode="ANY")))
        return canonical(data)

    def decode_response(self, kind, raw):
        if not self.induce:
            return super().decode_response(kind, raw)
        out = ToolRequest.decode_response(self, kind, raw)
        info = out.get("native_tool")
        if info is None:
            return out
        out["response"] = None
        info["accepted"] = False
        info.pop("name", None)
        if info["calls"] == 1 and not info["text_present"]:
            (call,), _ = _native_calls(kind, raw)
            if call.get("name") == "save_workflows" and valid_library(call.get("args")):
                info.update(accepted=True, name=call["name"])
                out["response"] = canonical(call["args"]).decode("utf8")
        return out


def successful(episodes):
    trajectories = []
    for episode in episodes:
        if episode["accepted"]:
            parse(episode["choices"])
            trajectories.append(dict(task="rollup", observation=episode["job"],
                                     actions=[dict(name="publish_rollup", args=episode["choices"])],
                                     outcome=dict(accepted=True, cost=episode["cost"])))
    return trajectories


def induce(slot, model, rules, trajectories):
    require(bool(trajectories))
    return StudyRequest(slot, model, dict(
        operation="induce_workflows", task_rules=rules, trajectories=trajectories,
        assignment="Extract reusable workflows from these successful histories for future roll-ups. "
                   "Describe the goal of each routine and the observed state and action at each step. "
                   "Use placeholders for instance-specific values. Include no private reasoning. "
                   "Call save_workflows once with one or more routines, at most 160 words and "
                   "2048 UTF-8 bytes of compact JSON in total."))


def rule_library(trajectories, pick):
    """One template and one native action signature here. Retain concrete arguments."""
    require(pick in (0, 1) and len(trajectories) <= 2)
    if not trajectories:
        return None
    require(all(t["task"] == "rollup" and [x["name"] for x in t["actions"]] == ["publish_rollup"]
                for t in trajectories))
    chosen = trajectories[pick % len(trajectories)]
    parse(chosen["actions"][0]["args"])
    return dict(workflows=[chosen])
