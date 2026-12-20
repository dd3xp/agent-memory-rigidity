"""Check both physical states, the native inputs and all solutions with no model access."""
from argparse import ArgumentParser
from collections import Counter
from itertools import permutations, product
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .availability_design import CAP, STUDY, check_plan
from .availability_score import summarize
from .availability_state import AvailabilityGraph, FLAG, branch, checked, presentation, signatures
from .availability_trial import execute
from .incumbent_control import equal_menu
from .route_breadth import fork
from .runner import load, save
from .selective_control import target_for
from .selective_graph import ALIASES, EMPTY, METHODS, STAGED
from .split_efficiency import _work
from .split_release import PAIRS, build


def scripted(req):
    from tests.test_selective import scripted as previous, synthetic
    from .semantic_design import RECIPE

    c = req.content
    if "checked_release" not in c:
        return previous(req)
    if c["state"][FLAG] and ("saved_experience" in c or c["checked_release"]["whole_release_check"] == "verified"):
        return synthetic(req, ["publish"])
    site = c["available_workspaces"][0]
    rules = c["current_catalog"]["current_view_contract"]
    orders = [RECIPE[rules[s]] for s in ("east", "west")]
    steps = ["read " + key for key in site["artifacts"]]
    steps.append(" ".join([site["kind"], *orders]))
    return synthetic(req, steps + ["publish"])


def check_first(base, graph, goal, counts):
    """Each command is terminal or merges both starts, so every remaining suffix agrees."""
    commands = ["reset", "publish", "read unavailable"] + ["read "+x for x in sorted(ALIASES)]
    commands += [" ".join((op, *pair)) for op, pair in product(METHODS, PAIRS)]
    for cmd in commands:
        observed = []
        for keep, start in ((True, STAGED), (False, EMPTY)):
            state = branch(base, keep)
            event, = state.apply([cmd.split()])
            status, work, _ = graph.step(start, cmd)
            if event["status"] != status or _work(state)-12288 != work:
                raise ValueError("Physical first action differs from graph")
            observed.append((status, work, state.observation(), state.staged))
        a, b = observed
        if cmd == "publish":
            if a[0] != ("published" if goal == "neither" else "rejected") or b[0] != "rejected":
                raise ValueError("Unexpected direct result")
        elif a[0] not in ("rejected", "published"):
            if a != b:
                raise ValueError("State did not merge after first valid read or reset")
        elif a[:2] != b[:2]:
            raise ValueError("Invalid action differs by availability")
        counts["first_commands"] += 1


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
            task = build(root/g["name"]/goal, p["heldout"], p["menu_seed"], "distinct", g["width"], target)
            base, hashes = checked(task, orders, target)
            if fingerprints.setdefault(g["owner"], hashes) != hashes:
                raise ValueError("Different physical products")
            graph = AvailabilityGraph(menu, orders, goal)
            check_first(base, graph, goal, counts)
            texts, flags, scenes = {}, {}, set()
            for keep, start in ((True, STAGED), (False, EMPTY)):
                t = branch(base, keep)
                direct = keep and goal == "neither"
                if (graph.distance(start, 16) != (0 if direct else 12288)
                        or graph.distance(start, 3) != (0 if direct else None)):
                    raise ValueError("Different shortest paths")
                for text in (None, "Synthetic workflow."):
                    req = presentation(base, "control", [], text, keep)
                    a, b, scene, group = signatures(req, text, keep)
                    if texts.setdefault(text, a) != a or flags.setdefault(keep, b) != b:
                        raise ValueError("Non-isolated inputs")
                    scenes.add(scene)
                    masked.add(group)
                for site, (method, price, _) in menu.items():
                    exact = 0
                    if price != 5888:
                        raise ValueError("Unexpected price")
                    for files, recipe in product(permutations(t.families[site]), PAIRS):
                        steps = [["read", x] for x in files] + [[method, *recipe], ["publish"]]
                        trial = fork(t)
                        events = trial.apply(steps)
                        out = graph.evaluate("execute", [" ".join(s) for s in steps], keep)
                        if ([e["status"] for e in events] != [e["status"] for e in out["path"]]
                                or trial.published != (recipe == target) or trial.published != out["delivered"]
                                or _work(trial)-12288 != out["work"] or out["work"] != 12288
                                or hashes[trial.observation()["candidate_sha256"]] != out["submitted"]):
                            raise ValueError("A method, order, price or acceptance predicate differs")
                        exact += int(trial.published)
                        counts["recipe_checks"] += 1
                    if exact != 2:
                        raise ValueError("Every method requires exactly one correct recipe")
                    counts["methods_checked"] += 1
            if len(scenes) != 1:
                raise ValueError("Scene mismatch")
            counts["worlds"] += 1
            graph.distance.cache_clear()
        if len(masked) != 1:
            raise ValueError("Goal leaked outside the catalog and whole product check")
    for menus in earlier.values():
        order = sorted(menus)
        for a, b in zip(order, order[1:]):
            if not menus[a].items() <= menus[b].items():
                raise ValueError("Menu is not nested")
    if (len(set().union(*fingerprints.values())) != 32 or counts !=
            dict(worlds=72, methods_checked=360, recipe_checks=2880, first_commands=2520)):
        raise ValueError("Incomplete control or product collision")
    return dict(counts)


def qualify(plan):
    with TemporaryDirectory() as td:
        root = Path(td)
        controls = graph_check(plan, root/"controls")
        report, calls = execute(root/"suite", plan, scripted, workers=4)
        stats = summarize(plan, report)
        if (len(calls) != CAP or stats["registered"]["net"] != 48 or len(stats["stable"]) != 24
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
