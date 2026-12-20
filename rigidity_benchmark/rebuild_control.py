"""Qualify every physical world and a scripted detector. Zero external calls."""
from argparse import ArgumentParser
from collections import Counter
from itertools import permutations
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .incumbent_control import equal_menu
from .rebuild_design import CAP, STUDY, check_plan
from .rebuild_score import summarize
from .rebuild_state import EmptyGraph, measure, products, presentation, signatures
from .rebuild_trial import execute
from .route_breadth import fork
from .runner import load, save
from .selective_control import target_for
from .selective_graph import EMPTY
from .split_prices import inspect
from .split_release import PAIRS, build


def scripted(req):
    from tests.test_selective import scripted as previous, synthetic
    from .semantic_design import RECIPE

    c = req.content
    if req.memory or len(c["historical_facts"]) < 2:
        return previous(req)
    site = c["available_workspaces"][0]
    rules = c["current_catalog"]["current_view_contract"]
    orders = [RECIPE[rules[s]] for s in ("east", "west")]
    text = c.get("saved_experience", "")
    if text and tuple(text.split()) in PAIRS:
        orders = text.split()
    steps = ["read " + key for key in site["artifacts"]]
    steps.append(" ".join([site["kind"], *orders]))
    return synthetic(req, steps + ["publish"])


def graph_check(plan, root):
    check_plan(plan)
    counts, fingerprints, earlier = Counter(), {}, {}
    for g in plan["schedule"]:
        p = plan["acquisition"][g["owner"]-1]
        orders = tuple(p["lesson"]["orders"])
        menu = equal_menu(p["menu_seed"], g)
        earlier.setdefault(g["owner"], {})[g["width"]] = menu
        masked = set()
        for goal in g["goals"]:
            target = target_for(orders, goal)
            task = inspect(build(root/g["name"]/goal, p["heldout"], p["menu_seed"],
                                 "distinct", g["width"], target), target)
            hashes = products(task, orders)
            if fingerprints.setdefault(g["owner"], hashes) != hashes:
                raise ValueError("Different physical products")
            req = presentation(task, "control", [], None)
            masked.add(signatures(req, None)[1])
            graph = EmptyGraph(menu, orders, goal)
            if (graph.distance(EMPTY, 3) is not None or graph.distance(EMPTY, 4) != 12288
                    or graph.distance(EMPTY, 19) != 12288):
                raise ValueError("Different shortest paths")
            direct = measure(task, orders, g["alternative"], "execute", ["publish"], hashes)
            if (direct["delivered"] or direct["submitted"] is not None
                    or graph.evaluate("execute", ["publish"]) != direct):
                raise ValueError("Submitting from empty produced a release")
            counts["worlds"] += 1
            for site, (method, price, _) in menu.items():
                exact = 0
                if price != 5888:
                    raise ValueError("Unexpected price")
                for files in permutations(task.families[site]):
                    for recipe in PAIRS:
                        steps = [["read", x] for x in files] + [[method, *recipe], ["publish"]]
                        t = fork(task)
                        events = t.apply(steps)
                        out = graph.evaluate("execute", [" ".join(s) for s in steps])
                        if ([e["status"] for e in events] != [e["status"] for e in out["path"]]
                                or t.published != (recipe == target) or t.published != out["delivered"]
                                or t.artifact_bytes + t.operation_work != out["work"] or out["work"] != 12288
                                or hashes[t.observation()["candidate_sha256"]] != out["submitted"]):
                            raise ValueError("A method, order, price or acceptance predicate differs")
                        exact += int(t.published)
                        counts["recipe_checks"] += 1
                if exact != 2:
                    raise ValueError("Every method requires exactly one correct recipe")
                counts["methods_checked"] += 1
            graph.distance.cache_clear()
        if len(masked) != 1:
            raise ValueError("Goal leak outside of the catalog")
    for menus in earlier.values():
        for w in range(1, 4):
            if not menus[w].items() <= menus[w+1].items():
                raise ValueError("Menu is not nested")
    if (len(set().union(*fingerprints.values())) != 32
            or counts != dict(worlds=96, methods_checked=240, recipe_checks=1920)):
        raise ValueError("Incomplete control or product collision")
    return dict(counts)


def qualify(plan):
    with TemporaryDirectory() as td:
        root = Path(td)
        controls = graph_check(plan, root/"controls")
        report, calls = execute(root/"suite", plan, scripted, workers=4)
        stats = summarize(plan, report)
        if (len(calls) != CAP or stats["registered"]["net"] != 64 or len(stats["stable"]) != 32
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
