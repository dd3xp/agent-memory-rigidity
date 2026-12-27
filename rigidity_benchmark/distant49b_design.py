"""Preserve v49's roster and random order. Never ask for an attempted decision."""
from . import distant49_design as parent

PARENT = "fc91e7cc91677061e4b3e6c5ec347ca7c45f0487"
STUDY = "release-v49b-distant"
SOURCE = parent.SOURCE
CARRIED, INTERRUPTED, FRESH = 4, 2, 18
OFFSET = CARRIED + INTERRUPTED
HISTORIES = CARRIED + FRESH
CAP = 3 * FRESH + 2 * len(parent.CONDITIONS) * HISTORIES
ATTEMPT_CAP = CAP + parent.ATTEMPT_CAP - parent.CAP


def restricted(plan):
    """Keep the original scene, owner and call identities, including holes."""
    parent.allowed_slots(plan)
    groups = plan["schedule"]
    if [g["owner"] for g in groups] != list(range(1, OFFSET + FRESH + 1)):
        raise ValueError("Unrecognized original history order")
    return {**plan, "schedule": groups[:CARRIED] + groups[OFFSET:]}


def allowed_slots(plan):
    slots = parent.allowed_slots(plan)
    selected = restricted(plan)["schedule"]
    keep = {g["owner"] for g in selected}
    allowed = {k: v for k, v in slots.items() if v["block"] in keep and
               (v["phase"] == "evaluation" or v["block"] > OFFSET)}
    if len(allowed) != CAP or sum(v["phase"] == "acquisition" for v in allowed.values()) != 3 * FRESH:
        raise ValueError("Invalid remaining request set")
    return allowed
