"""Construct matched, isolated v77 requests. No transport or registration."""
from copy import deepcopy
import json

from research.build_reuse import canonical
from .feasibility77_request import request_content
from .price44_request import valid_note
from .schedule_offers import require
from .structure72_design import MODELS
from .structure72_request import Request
from .structure72_trial import materials

MODEL = MODELS["g35"]


def episode(job, result):
    plan = result["plan"]
    return dict(job=deepcopy(job), choices=None if plan is None else dict(order=list(plan)),
                submitted=plan is not None, accepted=result["delivered"], charges=result["charges"],
                cost=result["cost"], totals=result["totals"])


def writing(domain, slot, episodes):
    require(len(episodes) == 2)
    packet, _, _ = materials(domain, deepcopy(episodes), 0)
    rules = request_content(domain, episodes[0]["job"])["rules"]
    packet["task_rules"] = {k: rules[k] for k in ("job", "acceptance", "price")}
    return Request(slot, MODEL, packet)


def facts(episodes):
    require(len(episodes) == 2)
    return [{k: deepcopy(e[k]) for k in ("job", "accepted", "cost", "totals")} for e in episodes]


def verify_pair(pair, common, note):
    require(set(pair) == {"facts", "self"} and pair["facts"].slot != pair["self"].slot)
    require(note is None or valid_note(dict(workflow=note)))
    expected = Request(pair["facts"].slot, MODEL, deepcopy(common)).wire_bytes()
    require(pair["facts"].wire_bytes() == expected)
    for arm, request in pair.items():
        require(request.model == MODEL and request.kind == "google" and request.path == pair["facts"].path)
        raw = request.wire_bytes()
        require(len(raw) <= 32768)
        body = json.loads(raw)
        part = body["contents"][0]["parts"][0]
        packet = json.loads(part["text"])
        if arm == "self" and note is not None:
            require(packet.pop("saved_experience") == note)
        require(set(packet) == {"job", "rules", "operation", "historical_facts"})
        require(canonical(packet) == canonical(common))
        part["text"] = canonical(packet).decode()
        require(canonical(body) == pair["facts"].wire_bytes())
    require((pair["facts"].wire_bytes() == pair["self"].wire_bytes()) == (note is None))


def paired(domain, job, episodes, note, slots):
    """An invalid workflow leaves both assignments as two independent facts sessions."""
    if not valid_note(dict(workflow=note)):
        note = None
    common = request_content(domain, job)
    common["historical_facts"] = facts(episodes)
    pair = {}
    for arm in ("facts", "self"):
        content = deepcopy(common)
        if arm == "self" and note is not None:
            content["saved_experience"] = note
        pair[arm] = Request(slots[arm], MODEL, content)
    verify_pair(pair, common, note)
    return pair
