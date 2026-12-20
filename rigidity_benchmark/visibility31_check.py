"""File and graph checks on all enrolled scenes. No live model dependency."""
from argparse import ArgumentParser
from collections import Counter
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .visibility31_design import CAP, STUDY, check_plan, lessons, plan as roster, world_of
from .visibility31_score import summarize
from .visibility31_trial import execute
from .receipt_conflict_control import certify, files, products, staged
from .receipt_visibility_control import packet_ids
from .runner import load, save
from .selective_graph import Graph
from .split_control import edit_mask
from .split_learning import _inputs, _reserve
from .split_release import PAIRS, build


@lru_cache(maxsize=1)
def fixtures():
    return {r["slot"]: r for g in roster()["schedule"] for r in g["sequence"]}


def scripted(req):
    """Synthetic extremes only. Source labels never appear in real decision inputs."""
    from tests.test_selective import scripted as learn, synthetic

    data = req.content
    if "prepublication_check" not in data:
        return learn(req)
    item = fixtures()[req.slot]
    site = data["available_workspaces"][-1]
    i = item["incumbent"]
    recipe = {"off": i if item["visible"] else item["target"],
              "current": item["target"], "stale": i ^ 3}[item["arm"]]
    steps = ["read "+a for a in site["artifacts"]]
    return synthetic(req, steps + [site["kind"]+" "+"|".join(PAIRS[recipe]), "publish"])


def graph_check(plan, root):
    check_plan(plan)
    seen, checks, rows = set(), Counter(), 0
    for lesson in lessons():
        for j, seed in enumerate(lesson.seeds):
            task = build(root/"old"/str(lesson.owner)/str(j), seed, seed+37, "distinct", 1, lesson.orders)
            _reserve(seen, _inputs(task))
    mirror = {}
    for group in plan["schedule"]:
        for item in group["sequence"][::6]:
            scene = world_of(group["owner"], item)
            base, layout = files(root/item["slot"], scene, item["heldout"], item["menu_seed"])
            labels = products(base, scene.target)
            idx = item["scene"]
            if idx not in mirror:
                _reserve(seen, _inputs(base))
                mirror[idx] = packet_ids(base)
            if packet_ids(base) != mirror[idx] or len(mirror[idx]) != 8:
                raise ValueError("Failed mirror comparison")
            for i in scene.origins:
                task = staged(base, scene, i)
                graph = Graph(layout, PAIRS[i], edit_mask(PAIRS[i], PAIRS[scene.target]))
                checks.update(certify(task, graph, labels, i, scene.target))
                graph.distance.cache_clear()
                rows += 1
    if (len(seen) != 64 or len(mirror) != 16 or rows != 32 or checks != {"wrong_method": 3072, "target": 256,
            "opposite": 256, "repeat": 256, "both_wrong": 256, "probes": 224}):
        raise ValueError("Wrong support")
    return dict(file_sets=len(mirror), worlds=rows, routes=sum(checks.values()), checks=checks,
                distinct_anchor_files=len(seen), layout_sha256=digest(canonical(sorted(seen))))


def qualify(plan):
    with TemporaryDirectory() as td:
        root = Path(td)
        controls = graph_check(plan, root/"controls")
        report, calls = execute(root/"suite", plan, scripted, workers=4)
        stats = summarize(plan, report)
        if (len(calls) != CAP or stats["registered"]["shown_only"] != 32 or len(stats["controls"]) != 64
                or len(stats["pairs"]) != 96 or stats["registered"]["delivery_net_by_hiding"] != 32
                or any(row["outcomes"]["stale"]["route"] != "opposite" for row in stats["controls"])
                or any(len(c["physical_attempts"]) != 1 or c["physical_attempts"][0]["status"] != "fixture"
                       for c in calls)):
            raise ValueError("Synthetic publication identities or interventions failed")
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
