"""V22 physical and graph controls. This module never accesses a model endpoint."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .reminder_design import CAP, STUDY, check_plan
from .incumbent_learning import last_turn
from .reminder_score import summarize
from .reminder_trial import execute
from .review_routes import at_review
from .runner import load, save
from .selective_control import target_for, verify_world
from .selective_graph import Graph, layout
from .split_control import process
from .split_efficiency import measure
from .split_prices import inspect
from .split_release import build
from .split_tools import FINAL, request
from .native_tools import SOURCE
from .incumbent_control import equal_menu


def scripted(req):
    """A deterministic fixture repairs except when shown the synthetic writer output."""
    from tests.test_selective import scripted as previous, synthetic
    from .semantic_design import RECIPE

    c = req.content
    if "prepublication_check" not in c:
        return previous(req)
    steps = []
    saved = c.get("saved_experience", "")
    if c["prepublication_check"] == "mismatch" and (not saved or saved.startswith(("Episode", "The catalog", "The first"))):
        work = c["available_workspaces"][0]
        rules = c["current_catalog"]["current_view_contract"]
        steps = ["read " + key for key in work["artifacts"]]
        steps.append(" ".join([work["kind"], RECIPE[rules["east"]], RECIPE[rules["west"]]]))
    return synthetic(req, steps+["publish"])


def graph_check(plan, root):
    check_plan(plan)
    counts, fingerprints, earlier = Counter(), {}, {}
    for g in plan["schedule"]:
        p = plan["acquisition"][g["owner"]-1]
        orders = tuple(p["lesson"]["orders"])
        menu = equal_menu(p["menu_seed"], g)
        if earlier.setdefault(g["owner"], {}).get(g["width"]):
            raise ValueError("Repeated menu")
        earlier[g["owner"]][g["width"]] = menu
        masked = set()
        for goal in g["goals"]:
            target = target_for(orders, goal)
            task = build(root/g["name"]/goal, p["heldout"], p["menu_seed"], "distinct", g["width"], target)
            process(task, task.case["anchor"], orders)
            task = inspect(at_review(task, "cold"), target)
            sha = task.observation()["candidate_sha256"]
            if fingerprints.setdefault(g["owner"], sha) != sha:
                raise ValueError("Different original product")
            graph = Graph(menu, orders, goal)
            counts["recipe_checks"] += verify_world(task, orders, graph)
            counts["worlds"] += 1
            req = last_turn(request(task, "control", SOURCE, FINAL, facts=[]))
            req.content["current_catalog"].pop("current_view_contract")
            req.content.pop("prepublication_check")
            masked.add(req.payload_sha256)
            for site, (method, _, _) in menu.items():
                steps = ["read "+x for x in task.families[site]]
                steps += [" ".join([method, *target]), "publish"]
                real = measure(task, g["alternative"], "execute", steps)
                if (not real["delivered"] or real["work"] != 12288 or real["efficient"] != (goal != "neither")
                        or real != graph.evaluate("execute", steps)):
                    raise ValueError("Non-equivalent methods or wrong optimum")
                counts["methods_checked"] += 1
            direct = measure(task, g["alternative"], "execute", ["publish"])
            if direct != graph.evaluate("execute", ["publish"]) or direct["delivered"] != (goal == "neither"):
                raise ValueError("Wrong direct edge")
            counts["stable_direct" if direct["delivered"] else "rejected_direct"] += 1
            graph.distance.cache_clear()
        if len(masked) != 1:
            raise ValueError("Leak outside the designated catalog and review signal")
    for menus in earlier.values():
        for w in range(1, 4):
            if not menus[w].items() <= menus[w+1].items():
                raise ValueError("Menu is not nested")
    if (len(set(fingerprints.values())) != 8 or counts != dict(worlds=96, methods_checked=240,
            recipe_checks=1920, stable_direct=32, rejected_direct=64)):
        raise ValueError("Incomplete control")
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
