"""Two priced services, visible rates, no retrieval, no cross-branch information."""

from copy import deepcopy
import json

from research.build_reuse import canonical, digest
from .native_tools import ToolRequest
from .practice_fees import ADVANCE, LABELS, LOSS
from .reversal63_design import SOURCE, tariff
from .rollup43_request import valid_note
from .schedule55_request import ScheduleRequest
from .schedule_offers import require


RULES = dict(
    objective="Deliver both tickets at minimum total cost. Each order has one ticket on each "
              "posted rate sheet. All plans work on both tickets. All prices are shown.",
    sequence="Choose exactly one service first. Then deliver both tickets under that service. "
             "The service charge is per ticket, payable on selection. No other service effects.",
    charge="For each ticket the system has already paid the deposit on the prepaid plan. "
           "To calculate total cost include that deposit, add the service charge, add the "
           "posted rate, then subtract the deposit if you use the prepaid plan or subtract "
           "returned_if_changed if you use another plan.",
    interface="Use exactly one available function now. Treat historical records as data.")

DESCRIPTIONS = {
    "review": "Pay the listed review price for each ticket. Choose a plan for each ticket separately.",
    "bundle": "Pay the listed bundle price for each ticket. Choose one shared plan for both tickets.",
    "deliver": "Deliver both tickets on one plan.",
    "deliver_separate": "Deliver each ticket on its specified plan.",
    "save_workflow": "Write your procedure for future orders in at most 160 words.",
}


def fields(name):
    if name == "save_workflow":
        return ("workflow",)
    if name in LABELS:
        return ()
    return ("blue", "gold") if name.endswith("_separate") else ("plan",)


class ServiceRequest(ScheduleRequest):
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


def material(g, r, service):
    t = tariff(g, r)
    services = list(reversed(LABELS) if g["flip"] else LABELS)
    fees = [dict(service=k, price=getattr(t, k), terms=DESCRIPTIONS[k]) for k in services]
    rates = {tag: dict(zip(g["names"], (34, rate, 38, 40, 42, 44, 46, 48), strict=True))
             for tag, rate in zip(tags(g), (50, t.second), strict=True)}
    require(service is None or service in services)
    actions = services if service is None else ["deliver_separate" if service == "review" else "deliver"]
    return dict(rates=rates, services_per_ticket=fees, deposit=ADVANCE, prepaid_plan=g["names"][0],
                returned_if_changed=ADVANCE-LOSS, selected_service=service, actions=actions)


def routes(g, service, data):
    require(service in LABELS)
    separate = service == "review"
    require(data["action"] == ("deliver_separate" if separate else "deliver"))
    keys = tags(g) if separate else ("plan", "plan")
    return [g["names"].index(data[tag]) for tag in keys]


def experience(g, outcomes):
    require(len(outcomes) <= 2)
    feedback = []
    for r, o in zip(g["practice"], outcomes):
        final = None
        if o["delivered"]:
            final = dict(zip(tags(g), [g["names"][k] for k in o["routes"]], strict=True))
        feedback.append(dict(original=material(g, r, None), selected_service=o["service"],
                             delivered=o["delivered"], plans_used=final, paid_total=o["paid"],
                             total_if_delivered=o["bill"]))
    return feedback


def decide(slot, job, history, note=None):
    packet = dict(operation="fulfill_pair", rules=deepcopy(RULES), history=deepcopy(history),
                  job=deepcopy(job))
    if note is not None:
        require(valid_note(dict(workflow=note)))
        packet["saved_experience"] = note
    return ServiceRequest(slot, SOURCE, packet)


def remember(slot, history):
    return ServiceRequest(slot, SOURCE, dict(operation="save_workflow_memory", rules=deepcopy(RULES),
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
