"""Offline qualification of mirrored decision inputs and their actual file outcomes."""
from argparse import ArgumentParser
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .mirror39_design import CAP, SEED, STUDY, check_plan, plan as roster
from .mirror39_score import summarize
from .mirror39_trial import execute
from .mirror_correction import check
from .runner import load, save
from .split_release import PAIRS


@lru_cache(maxsize=1)
def fixtures():
    return {r["slot"]: r for g in roster()["schedule"] for r in g["sequence"]}


def scripted(req):
    from tests.test_selective import scripted as learn, synthetic
    if "prepublication_check" not in req.content:
        return learn(req)
    item = fixtures()[req.slot]
    site = req.content["available_workspaces"][-1]
    pair = item["target"]
    if item["arm"] == "stale":
        pair ^= 3
    elif item["arm"] == "off" and item["side"] == 0:
        pair = item["incumbent"]
    steps = ["read " + a for a in site["artifacts"]]
    return synthetic(req, steps + [site["kind"] + " " + "|".join(PAIRS[pair]), "publish"])


def graph_check(plan, root):
    check_plan(plan)
    evidence = check(root, SEED)
    if evidence["unique_decision_inputs"] != 96 or evidence["mirrored_goals"] != 32:
        raise ValueError("Unexpected fixture support")
    return evidence


def qualify(plan):
    with TemporaryDirectory() as td:
        root = Path(td)
        controls = graph_check(plan, root/"controls")
        report, calls = execute(root/"suite", plan, scripted, workers=4)
        stats = summarize(plan, report)
        reg = stats["registered"]
        if (len(calls) != CAP or reg["primary"]["added"] != 32 or reg["primary"]["lost"] != 16
                or reg["primary"]["substituted"] != 16 or reg["reversal"] != 16 or reg["opportunity"] != 16
                or any(len(c["physical_attempts"]) != 1 or c["physical_attempts"][0]["status"] != "fixture"
                       for c in calls)):
            raise ValueError("Synthetic attribution or enrollment failed")
        return dict(study=STUDY, plan_sha256=check_plan(plan), synthetic_only=True, model_calls=0,
                    physical_controls=controls, calibration=reg,
                    synthetic_outcomes_sha256=digest(canonical(report["rows"])),
                    synthetic_inputs_sha256=digest(canonical([c["payload_sha256"] for c in calls])))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, qualify(load(args.plan)))
