"""Offline qualification of mirrored decision inputs and their actual file outcomes."""
from argparse import ArgumentParser
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .symmetric40_design import CAP, SEED, STUDY, check_plan, plan as roster
from .symmetric40_score import summarize
from .symmetric40_trial import execute
from .mirror_correction import past_names
from .symmetric_repair import _routes
from .receipt_conflict_control import files, products
from .mirror_correction import stage
from .symmetric40_design import scenes, settings
from collections import Counter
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
    if item["arm"] == "A":
        pair ^= 1
    elif item["arm"] == "B":
        pair ^= 2
    elif item["arm"] == "off" and item["target"] in (0, 1):
        pair = item["incumbent"]
    steps = ["read " + a for a in site["artifacts"]]
    return synthetic(req, steps + [site["kind"] + " " + "|".join(PAIRS[pair]), "publish"])


def graph_check(plan, root):
    check_plan(plan)
    totals, refs = Counter(), {}
    for j, w in enumerate(scenes()):
        base, layout = files(root / str(j), w, *settings(w.panel))
        labels = products(base, w.target)
        if (set(layout).intersection(past_names(SEED, w.panel // 2))
                or sorted(layout)[w.panel] != base.case["anchor"]
                or refs.setdefault(w.panel, labels) != labels):
            raise ValueError("Unexpected panel intersection, product or alias")
        task = stage(base, w)
        if labels[digest(canonical(task.candidate))] != w.incumbent:
            raise ValueError("Incumbent is not the rejected physical product")
        totals.update(_routes(task, w, labels, layout))
    if len(refs) != 4 or len({tuple(sorted(row)) for row in refs.values()}) != 4:
        raise ValueError("Expected four distinct sets of products")
    return dict(panels=4, paired_scenes=len(scenes()), routes=dict(totals),
                actions_left=16, previous_work=13056, minimum=12288)


def qualify(plan):
    with TemporaryDirectory() as td:
        root = Path(td)
        controls = graph_check(plan, root/"controls")
        report, calls = execute(root/"suite", plan, scripted, workers=4)
        stats = summarize(plan, report)
        reg = stats["registered"]
        if (len(calls) != CAP or reg["net"] != 64 or reg["n"] != 32
                or sum(r["change"]["lost_crossover"] for r in stats["cells"]) != 16
                or sum(r["change"]["appropriate_delta"] for r in stats["cells"]) != 16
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
