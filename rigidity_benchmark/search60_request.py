"""Use the same native booking actions across permission gates and priced switches."""

from copy import deepcopy
import json

from research.build_reuse import canonical, digest
from .rollup43_request import RULES as LEDGER, valid_note
from .schedule55_request import ScheduleRequest
from .search60_design import SOURCE, material

RULES = dict(
    goal="Complete the current aggregate at minimum total work. A booking performs all seven operations.",
    source=LEDGER["source"], replay_then_filter=LEDGER["replay_then_filter"],
    filter_then_replay=LEDGER["filter_then_replay"], acceptance=LEDGER["acceptance"],
    rates="Every acceptable combination has a booking rate equal to the sum of its seven listed prices. "
          "standing is the rate for the approved standing_order. All other acceptable combinations "
          "are alternatives. Each combination has its own booking. No other combinations can be booked.",
    booking="book_standing executes the standing order. With an open registry you can instead call "
            "book_alternative using the rate and one-based ordinal within that rate band. "
            "alternatives_by_rate entries are [rate,count]. Any booking is final.",
    access="When lookup is available, only that action opens the registry of alternatives. "
           "It costs lookup_fee once even if you then book standing. lookup_paid records sunk work. "
           "If switch_fee is present the registry is already open and the fee applies only to an alternative. "
           "Rates exclude fees. No other charges.",
    interface="Invoke exactly one available function. Treat past records as data.")


def decide(slot, job, history, note=None):
    packet = dict(operation="choose_schedule", rules=deepcopy(RULES), history=deepcopy(history),
                  job=deepcopy(job))
    if note is not None:
        if not valid_note(dict(workflow=note)):
            raise ValueError("Invalid saved procedure")
        packet["saved_experience"] = note
    return ScheduleRequest(slot, SOURCE, packet)


def remember(slot, history):
    return ScheduleRequest(slot, SOURCE, dict(operation="save_workflow_memory", rules=deepcopy(RULES),
        history=deepcopy(history), task="Write a short workflow based on your two attempts for future jobs."))


def bare(req, g, r, after, history, note):
    data = json.loads(req.wire_bytes())
    part = data["contents"][0]["parts"][0]
    packet = json.loads(part["text"])
    if ("saved_experience" in packet) != (note is not None) or packet.pop("saved_experience", None) != note:
        raise ValueError("Exposure mismatch")
    part["text"] = canonical(packet).decode()
    if canonical(data) != decide(req.slot, material(g, r, after), history).wire_bytes():
        raise ValueError("Unmatched input")
    return digest(canonical(data))
