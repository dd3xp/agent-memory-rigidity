"""Gemini development only. Each note is authored once from two actual practice receipts."""
from . import calibration74_trial as engine
from . import continuity76_design as d
from . import structure72_trial as original
from .calibration74_trial import Transport
from .price44_request import valid_note
from .schedule_offers import require
from .structure72_request import Request, request_content
from .timing61_trial import ask


def learn(group, model, adapter, audit):
    episodes, old = [], []
    domain = group["domain"]
    for spec, slot in zip(group["family"]["practice"], group["practice"], strict=True):
        content = request_content(domain, spec, episodes[-1] if episodes else None)
        outcome = original.action(domain, Request(slot, model, content), adapter, audit)
        plan = outcome["plan"]
        choices = None if plan is None else dict(order=list(plan))
        episodes.append(dict(job=spec, choices=choices, submitted=plan is not None,
                             accepted=outcome["delivered"], charges=outcome["charges"], cost=outcome["cost"]))
        old.append(outcome)
    packet, _, _ = original.materials(domain, episodes, group["pick"])
    packet["assignment"] += " If you succeeded, include one worked example from a job you completed."
    args = ask(adapter, Request(group["writing"]["procedure"], model, packet), audit)
    notes = dict(facts=None, procedure=args["workflow"] if valid_note(args) else None)
    return dict(owner=group["owner"], old=old, notes=notes)


def packet(group, history, case, model):
    spec = dict(case, width=case["width"] + "_" + case["display"])
    req, _ = original.heldout(group, history, spec, model)
    require(req.content["job"] == d.job(group, case))
    return req


def run(folder, plan, adapter, replay=False):
    require(plan["study"] == d.STUDY)
    return engine.run(folder, plan, adapter, replay, learn=learn, make_request=packet, get_job=d.job)


def verify_cell(folder, cell):
    return engine.verify_cell(folder, cell, design=d, runner=run)
