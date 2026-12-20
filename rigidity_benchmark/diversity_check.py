"""Offline checks of four targets, every site and tool and a known nonzero contrast."""
from argparse import ArgumentParser
from collections import Counter
from itertools import permutations, product
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .diversity_design import CAP, GOALS, STUDY, check_plan, target_for
from .diversity_score import summarize
from .diversity_state import LABELS, environment, sites
from .diversity_trial import execute
from .rebuild_state import EmptyGraph, measure, products
from .runner import load, save
from .selective_graph import EMPTY, METHODS
from .semantic_design import RECIPE
from .split_control import edit_mask
from .split_release import PAIRS, build


def scripted(req):
    from tests.test_selective import scripted as learn, synthetic

    c = req.content
    if req.memory or len(c["available_workspaces"]) == 1:
        return learn(req)
    site = c["available_workspaces"][-1]
    orders = c.get("saved_experience", "").split()
    if not orders:
        rules = c["current_catalog"]["current_view_contract"]
        orders = [RECIPE[rules[s]] for s in ("east", "west")]
    steps = ["read " + key for key in site["artifacts"]]
    steps.append(site["kind"] + " " + "|".join(orders))
    return synthetic(req, steps + ["publish"])


def check_world(task, info, old, goal, hashes):
    graph = EmptyGraph(info, old, goal)
    if (graph.distance(EMPTY, 3) is not None or graph.distance(EMPTY, 4) != 12288
            or graph.distance(EMPTY, 19) != 12288):
        raise ValueError("Changed optimum")
    other = next(k for k, v in info.items() if v[2] == "alternative")
    counts = Counter()
    for site, family in task.families.items():
        for keys, method, recipe in product(permutations(family), METHODS, PAIRS):
            actions = ["read "+k for k in keys] + [" ".join((method, *recipe)), "publish"]
            real = measure(task, old, other, "execute", actions, hashes)
            valid = info[site][0] == method
            if (graph.evaluate("execute", actions) != real or real["goal"] != goal
                    or real["delivered"] != (valid and recipe == target_for(old, goal))
                    or real["submitted"] != (edit_mask(old, recipe) if valid else None)):
                raise ValueError("Physical product or graph disagrees with one of the interventions")
            counts["delivered" if real["delivered"] else "wrong_order" if valid else "invalid_method"] += 1
    graph.distance.cache_clear()
    if counts != dict(delivered=8, wrong_order=24, invalid_method=96):
        raise ValueError("Wrong path counts")
    counts.update(worlds=1, routes=128)
    return counts


def graph_check(plan, root):
    check_plan(plan)
    counts = Counter()
    for i, old in enumerate(PAIRS):
        p = plan["acquisition"][i]
        seed = p["menu_seed"]
        holder = None
        for goal in GOALS:
            here = root/str(i)/goal
            target = target_for(old, goal)
            ref = build(here/"ref", p["heldout"], seed, "distinct", 4, target)
            for w, r in LABELS:
                task = environment(here/f"{w}-{r}", ref, target, seed, w, r)
                hashes = products(task, old)
                if holder is None:
                    holder = hashes
                if hashes != holder or hashes[task.case["target_sha256"]] != goal:
                    raise ValueError("Fingerprint drift")
                counts.update(check_world(task, sites(seed, w, r), old, goal, hashes))
    if counts["routes"] != 20480:
        raise ValueError("Incomplete physical control")
    return dict(counts)


def qualify(plan):
    with TemporaryDirectory() as td:
        root = Path(td)
        controls = graph_check(plan, root/"controls")
        report, calls = execute(root/"suite", plan, scripted, workers=4)
        stats = summarize(plan, report)
        if (len(calls) != CAP or stats["registered"]["net"] != 96 or len(stats["stable"]) != 32
                or any(c["physical_attempts"][0]["status"] != "fixture" for c in calls)):
            raise ValueError("Scripted contrast failed")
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
