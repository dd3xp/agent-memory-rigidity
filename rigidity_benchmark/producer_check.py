"""Compare possible producers, every final order and a known nonzero paired contrast offline."""
from argparse import ArgumentParser
from collections import Counter
from itertools import permutations, product
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .availability_state import AvailabilityGraph
from .incumbent_control import equal_menu
from .producer_design import CAP, STUDY, aliases, check_plan
from .producer_score import summarize
from .producer_state import InputCheck, states
from .producer_trial import execute
from .route_breadth import fork
from .runner import load, save
from .selective_control import target_for
from .selective_graph import ALIASES, EMPTY, METHODS
from .split_efficiency import _work
from .split_release import PAIRS, build


def scripted(req):
    from tests.test_selective import scripted as previous, synthetic
    from .semantic_design import RECIPE

    c = req.content
    if "checked_release" not in c:
        return previous(req)
    options = {w["workspace"]: w for w in c["available_workspaces"]}
    record = c["checked_release"]
    producer = options[record["producer_workspace"]]
    rules = c["current_catalog"]["current_view_contract"]
    orders = [RECIPE[rules[s]] for s in ("east", "west")]
    site = next(w for w in options.values() if w["kind"] == METHODS[0])
    if (len(options) > 1 and producer == site and record["whole_release_check"] == "mismatch"):
        site = next(w for w in options.values() if w != producer)
        orders = record["recipe"].split("|")
    steps = ["read " + key for key in site["artifacts"]]
    steps.append(" ".join([site["kind"], *orders]))
    return synthetic(req, steps + ["publish"])


def check_first(expired, graph, counts):
    commands = ["reset", "publish", "read unavailable"] + ["read "+x for x in sorted(ALIASES)]
    commands += [" ".join((op, *pair)) for op, pair in product(METHODS, PAIRS)]
    for cmd in commands:
        after = []
        for base in expired.values():
            state = fork(base)
            event, = state.apply([cmd.split()])
            status, work, _ = graph.step(EMPTY, cmd)
            if event["status"] != status or _work(state)-12288 != work:
                raise ValueError("Physical first action differs from graph")
            after.append((status, work, state.observation(), state.staged))
            counts["first_commands"] += 1
        if after[0] != after[-1]:
            raise ValueError("An action distinguishes physical states")


def graph_check(plan, root):
    check_plan(plan)
    counts, fingerprints, earlier = Counter(), {}, {}
    ctrl = InputCheck()
    for g in plan["schedule"]:
        p = plan["acquisition"][g["owner"]-1]
        orders = tuple(p["lesson"]["orders"])
        menu = equal_menu(p["menu_seed"], g)
        if any(set(menu).intersection(aliases(k+37, 1).values()) for k in p["lesson"]["seeds"]):
            raise ValueError("Current workspace appeared during learning")
        earlier.setdefault(g["owner"], {})[g["width"]] = menu
        for goal in g["goals"]:
            target = target_for(orders, goal)
            task = build(root/g["name"]/goal, p["heldout"], p["menu_seed"], "distinct", g["width"], target)
            producers, expired, hashes = states(task, orders, target, g)
            if fingerprints.setdefault(g["owner"], hashes) != hashes:
                raise ValueError("Different physical products")
            graph = AvailabilityGraph(menu, orders, goal)
            check_first(expired, graph, counts)
            for item in g["sequence"]:
                if item["goal"] == goal:
                    base = producers[item["arm"].split("_")[1]]
                    ctrl.add(g, goal, item, base, [], dict(facts=None, note="Synthetic workflow."))
            if graph.distance(EMPTY,16) != 12288 or graph.distance(EMPTY,3) is not None:
                raise ValueError("Different shortest paths")
            for t in expired.values():
                counts["producers"] += 1
                for site, (method, price, _) in menu.items():
                    exact = 0
                    if price != 5888:
                        raise ValueError("Unexpected price")
                    for files, recipe in product(permutations(t.families[site]), PAIRS):
                        steps = [["read", x] for x in files] + [[method, *recipe], ["publish"]]
                        trial = fork(t)
                        events = trial.apply(steps)
                        out = graph.evaluate("execute", [" ".join(s) for s in steps], False)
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
            counts["worlds"] += 1
            graph.distance.cache_clear()
    ctrl.verify(earlier)
    for menus in earlier.values():
        order = sorted(menus)
        for a, b in zip(order, order[1:]):
            if not menus[a].items() <= menus[b].items():
                raise ValueError("Menu is not nested")
    methods = sum(g["width"] * (3 if g["width"] == 1 else 6) for g in plan["schedule"])
    if (len(set().union(*fingerprints.values())) != 32 or counts !=
            dict(worlds=72, producers=120, methods_checked=methods, recipe_checks=8*methods, first_commands=4200)):
        raise ValueError("Incomplete control or product collision")
    return dict(counts)


def qualify(plan):
    with TemporaryDirectory() as td:
        root = Path(td)
        controls = graph_check(plan, root/"controls")
        report, calls = execute(root/"suite", plan, scripted, workers=4)
        stats = summarize(plan, report)
        if (len(calls) != CAP or stats["registered"]["net"] != 64 or len(stats["stable"]) != 32
                or len(stats["single"]) != 24 or any(c["physical_attempts"][0]["status"] != "fixture" for c in calls)):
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
