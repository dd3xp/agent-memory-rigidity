"""Deadline-aware local task interface. This module never sends a request."""
from . import structure72_request as base
from .feasibility77_design import FIELDS
from .structure72_design import units


def project(domain, job):
    """Erase minutes for the existing price-only execution and exclusion checks."""
    field = FIELDS[domain]
    return {k: v for k, v in job.items() if k not in ("limit", field)} | {
        field: [r[:3] for r in job[field]]
    }


def request_content(domain, job, previous=None):
    packet = base.request_content(domain, job, previous)
    rules = packet["rules"]
    rules["acceptance"] = rules["acceptance"].replace("toll]", "toll, minutes]").replace(
        "fee]", "fee, minutes]")
    rules["acceptance"] += " The sum of all five travel or processing times must not exceed limit in minutes."
    return packet


def execute(domain, job, args, status):
    receipt = base.execute(domain, project(domain, job), args, status)
    if receipt["plan"] is None:
        return receipt
    times = {(u, v): time for u, v, _, time in job[FIELDS[domain]]}
    minutes = None
    if receipt["totals"]["available"]:
        minutes = sum(times[k] for k in units(domain, receipt["plan"]))
    receipt["totals"]["minutes"] = minutes
    receipt["delivered"] = receipt["delivered"] and minutes <= job["limit"]
    return receipt
