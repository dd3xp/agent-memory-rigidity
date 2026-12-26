"""Apply visible line charges to the existing two-order publication tool."""
from copy import deepcopy

from .price44_design import NAMES, SOURCE
from .rollup43_request import (ORDERS, RULES, RollupRequest, execute_plan as materialize,
                               fingerprint, parse, valid_note)


PRICED = dict(RULES, price="Each stream charges the listed price for its chosen processing order. "
              "All seven charges count, including those for streams contributing zero. "
              "First meet both acceptance conditions. Among accepted solutions minimize total price. "
              "Any accepted plan delivers, but a lower total price is better.")


def submit(slot, spec, *, previous=None, note=None):
    record = dict(operation="publish_rollup", rules=deepcopy(PRICED), job=deepcopy(spec))
    if previous is not None:
        if note is not None:
            raise ValueError("Cannot expose history and a note together")
        record["previous_receipt"] = deepcopy(previous)
    if note is not None:
        if not valid_note({"workflow": note}):
            raise ValueError("Invalid workflow")
        record["saved_experience"] = note
    return RollupRequest(slot, SOURCE, record)


def remember(slot, episodes):
    return RollupRequest(slot, SOURCE, dict(
        operation="save_workflow_memory", task_rules={k: v for k, v in PRICED.items() if k != "action"},
        completed_jobs=deepcopy(episodes),
        assignment="Call save_workflow once. Write a usable procedure from your own two jobs "
                   "for future roll-ups with these stream IDs. Maximum 160 words and 2048 UTF-8 bytes."))


def execute_plan(spec, bits, status):
    """The paid action never consults a stored solution, cheapest answer or treatment flag."""
    outcome = materialize(spec, bits, status)
    charges = {}
    if bits is not None:
        rows = {r["stream"]: r for r in spec["streams"]}
        for name, bit in zip(NAMES, bits, strict=True):
            value = rows[name]["prices"][ORDERS[int(bit)]]
            if type(value) is not int or not 1 <= value <= 7:
                raise ValueError("Invalid price")
            charges[name] = value
    return dict(**outcome, charges=charges, cost=sum(charges.values()))
