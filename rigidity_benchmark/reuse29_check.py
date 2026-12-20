"""Offline certification on the registered files, action grammar and full enrollment."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .diversity_state import sites
from .reuse29_design import CAP, STUDY, check_plan, lessons, world_of
from .reuse29_score import summarize
from .reuse29_trial import execute
from .runner import load, save
from .selective_reuse_control import ReuseGraph, certify, stage
from .semantic_design import RECIPE
from .split_learning import _inputs, _reserve
from .split_release import build


def scripted(req):
    from tests.test_selective import scripted as learn, synthetic

    data = req.content
    if "prepublication_check" not in data:
        return learn(req)
    if data["prepublication_check"] == "verified" or "saved_experience" in data:
        return synthetic(req, ["publish"])
    site = data["available_workspaces"][-1]
    rules = data["current_catalog"]["current_view_contract"]
    orders = [RECIPE[rules[s]] for s in ("east", "west")]
    steps = ["read "+a for a in site["artifacts"]]
    return synthetic(req, steps + [site["kind"]+" "+"|".join(orders), "publish"])


def graph_check(plan, root):
    check_plan(plan)
    seen, worlds, checks, files = set(), Counter(), Counter(), {}
    for lesson in lessons():
        for j, seed in enumerate(lesson.seeds):
            task = build(root/"old"/str(lesson.owner)/str(j), seed, seed+37, "distinct", 1, lesson.orders)
            _reserve(seen, _inputs(task))
    for group in plan["schedule"]:
        for item in group["sequence"][::2]:
            world = world_of(group["owner"], item)
            task = stage(root/item["slot"], world, group["heldout"], group["menu_seed"])
            graph = ReuseGraph(sites(group["menu_seed"], world.width, world.rotation), world)
            checks.update(certify(task, graph, world))
            graph.distance.cache_clear()
            key = group["owner"], world.free
            stamps = _inputs(task)
            if key not in files:
                _reserve(seen, stamps)
                files[key] = stamps
            if files[key] != stamps:
                raise ValueError("Layout identity changed")
            worlds[world.kind] += 1
    if (len(seen) != 64 or worlds != {"tolerated": 32, "critical": 32, "stable": 16, "double": 16}
            or checks != {"wrong_method": 9216, "rebuild_accepted": 1536, "rebuild_rejected": 1536}):
        raise ValueError("Wrong support")
    return dict(worlds=worlds, routes=sum(checks.values()), rebuilds=checks, direct=96, resets=192,
                distinct_anchor_files=len(seen), layout_sha256=digest(canonical(sorted(seen))))


def qualify(plan):
    with TemporaryDirectory() as td:
        root = Path(td)
        controls = graph_check(plan, root/"controls")
        report, calls = execute(root/"suite", plan, scripted, workers=4)
        stats = summarize(plan, report)
        if (len(calls) != CAP or stats["registered"]["facts_only"] != 32 or len(stats["controls"]) != 32
                or any(len(c["physical_attempts"]) != 1 or c["physical_attempts"][0]["status"] != "fixture"
                       for c in calls)):
            raise ValueError("Synthetic selective reuse policies failed")
        return dict(study=STUDY, plan_sha256=check_plan(plan), synthetic_only=True, model_calls=0,
                    physical_controls=controls, calibration=stats["registered"],
                    synthetic_outcomes_sha256=digest(canonical(report["rows"])),
                    synthetic_inputs_sha256=digest(canonical([c["payload_sha256"] for c in calls])))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, qualify(load(args.plan)))
