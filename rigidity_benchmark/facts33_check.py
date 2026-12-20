"""Synthetic tests of all roles, actual files and reconstruction before dispatch."""
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .compvis32_check import graph_check as check_source, scripted as old_script
from .compvis32_trial import execute as old_execute
from .facts33_design import CAP, STUDY, allowed_slots, check_plan, plan as roster, source_plan
from .facts33_score import summarize
from .facts33_trial import execute, prepare
from .split_release import PAIRS


@lru_cache(maxsize=1)
def fixtures():
    return allowed_slots(roster())


def scripted(req):
    from tests.test_selective import synthetic

    item = fixtures()[req.slot]
    site = req.content["available_workspaces"][-1]
    if len(req.content["historical_facts"]) != 2 or ("saved_experience" in req.content) != item["augmented"]:
        raise ValueError("Unexpected synthetic exposure")
    orders = item["target"]
    if item["arm"] == "stale" and item["augmented"]:
        orders = item["incumbent"] ^ 3
    if item["arm"] == "current" and not item["augmented"]:
        orders = item["incumbent"]
    steps = ["read "+a for a in site["artifacts"]]
    return synthetic(req, steps + [site["kind"]+" "+"|".join(PAIRS[orders]), "publish"])


def synthetic_source(folder):
    report, audit = old_execute(folder, source_plan(), old_script)
    return dict(report=report, audit=audit)


def graph_check(plan, root):
    check_plan(plan)
    return check_source(source_plan(), root)


def validate_source(root, plan, original):
    tasks, locked, _ = prepare(root, plan, original)
    if len(tasks) != 32 or len(locked) != CAP:
        raise ValueError("Unverified source")
    return digest(canonical({k: q.sha256 for k, q in locked.items()}))


def qualify(plan):
    with TemporaryDirectory() as td:
        root = Path(td)
        controls = graph_check(plan, root/"controls")
        source = synthetic_source(root/"source")
        report, calls = execute(root/"suite", plan, source, scripted, workers=4)
        stats = summarize(plan, report)
        if (len(calls) != CAP or len(stats["pairs"]) != 64 or stats["registered"]["excess_j"] != 32
                or stats["registered"]["net_deliveries"] != -32 or stats["stable"]["repeat"]["target"] != 32
                or any(len(c["physical_attempts"]) != 1 or c["physical_attempts"][0]["status"] != "fixture"
                       for c in calls)):
            raise ValueError("Synthetic publication identities or interventions failed")
        return dict(study=STUDY, plan_sha256=check_plan(plan), synthetic_only=True, model_calls=0,
                    physical_controls=controls, calibration=stats["registered"],
                    synthetic_outcomes_sha256=digest(canonical(report["rows"])),
                    synthetic_inputs_sha256=digest(canonical([c["payload_sha256"] for c in calls])))
