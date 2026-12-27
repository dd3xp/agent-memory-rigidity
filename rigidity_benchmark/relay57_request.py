"""Stateless requests for the two observed transfer decisions."""

from copy import deepcopy
import json

from research.build_reuse import canonical, digest
from .native_tools import ToolRequest
from .rollup43_request import valid_note
from .schedule55_request import ScheduleRequest
from .relay57_design import SOURCE, material


RULES = [
    "There are twelve boxes A through L, each on the left or right. Strings list box letters. "
    "Unlisted boxes are on the left in a location field. Each job is independent.",
    "First choose exactly one listed relay. Each row gives its ID and the boxes it moves. "
    "Moving a box switches it to the opposite side. The relay costs 2 in total.",
    "After dispatch you see current_right. Order exactly one correction, moving any subset of "
    "boxes to the opposite side at 1 per box. Use distinct uppercase box letters without spaces, "
    "in any order. An empty string orders no moves.",
    "Only the exact target_right set at the end delivers. A rejected job still incurs work. "
    "First ensure delivery, then minimize total work including correction. No more moves are possible.",
]


class Request(ScheduleRequest):
    def actions(self):
        if self.memory:
            return ["save_workflow"]
        return ["correct" if "selected" in self.content["job"] else "dispatch"]

    def wire_bytes(self):
        if self.kind != "google" or self.model != SOURCE:
            raise ValueError("Unexpected route")
        name, = self.actions()
        field, description = {
            "dispatch": ("relay", "Choose one available relay ID."),
            "correct": ("boxes", "Enter the box letters to move for the final correction."),
            "save_workflow": ("workflow", "Write your workflow in at most 160 words."),
        }[name]
        data = json.loads(ToolRequest.wire_bytes(self))
        schema = dict(type="object", properties={field: dict(type="string")}, required=[field])
        tool = dict(name=name, description=description, parameters=schema)
        data["tools"] = [dict(functionDeclarations=[tool])]
        return canonical(data)

    def parse(self, func):
        name, = self.actions()
        args = func.get("args")
        if func.get("name") != name or type(args) is not dict:
            return None
        if self.memory:
            return args if valid_note(args) else None
        field = "relay" if name == "dispatch" else "boxes"
        if set(args) == {field} and isinstance(args[field], str):
            return dict(action=name, **args)
        return None


def decide(slot, job, history, note=None):
    content = dict(operation="route_boxes", rules=deepcopy(RULES), history=deepcopy(history),
                   job=deepcopy(job))
    if note is not None:
        if not valid_note(dict(workflow=note)):
            raise ValueError("Invalid saved workflow")
        content["saved_experience"] = note
    return Request(slot, SOURCE, content)


def remember(slot, history):
    return Request(slot, SOURCE, dict(operation="save_workflow_memory", rules=deepcopy(RULES),
        history=deepcopy(history), task="Write a short workflow based on your two attempts for future jobs."))


def bare(req, row, relay, history, note):
    data = json.loads(req.wire_bytes())
    part = data["contents"][0]["parts"][0]
    packet = json.loads(part["text"])
    if ("saved_experience" in packet) != (note is not None) or packet.pop("saved_experience", None) != note:
        raise ValueError("Wrong exposure")
    part["text"] = canonical(packet).decode()
    baseline = decide(req.slot, material(row, relay), history)
    if canonical(data) != baseline.wire_bytes():
        raise ValueError("Non-workflow differences in exposure")
    return digest(canonical(data))
