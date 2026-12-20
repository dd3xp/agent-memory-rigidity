"""Offline verification of the selective correction graph on all planned held-out data."""
from argparse import ArgumentParser
from collections import Counter
from itertools import permutations
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .review_routes import at_review
from .route_breadth import fork
from .runner import load, save
from .selective_design import check_plan
from .selective_graph import EDITS, Graph, STAGED, layout
from .selective_trial import _request
from .split_control import process
from .split_prices import inspect, reprice, schedules
from .split_release import PAIRS, build


def target_for(old, goal):
    (pair,) = (p for p in PAIRS if (p[0] != old[0], p[1] != old[1]) ==
               (goal == "east", goal == "west"))
    return pair


def blind_signature(base, task):
    """Remove only the current contracts from a note-free input with constant empty facts."""
    req = _request(base, task, {"facts": [], "note": None}, {"slot": "test", "arm": "facts"})
    req.content["current_catalog"].pop("current_view_contract")
    return req.payload_sha256


def verify_world(task, old, graph):
    """Exercise every algorithm, order pair and file permutation against actual target hashes."""
    products, successes, trials = {}, [], 0
    for workspace, (method, fee, _) in graph.menu.items():
        if len(task.families[workspace]) != 2:
            raise ValueError("Missing files")
        for paths in permutations(task.families[workspace]):
            ready = fork(task)
            reads = ready.apply([["read", key] for key in paths])
            if [e["charged_bytes"] for e in reads] != [fee, fee]:
                raise ValueError("Graph prices differ from physical work")
            for pair in PAIRS:
                trial = fork(ready)
                op, submission = trial.apply([[method, *pair], ["publish"]])
                trials += 1
                if op["status"] != "materialized":
                    raise ValueError("Graph method unavailable")
                fingerprint = trial.observation()["candidate_sha256"]
                if not fingerprint or products.setdefault(pair, fingerprint) != fingerprint:
                    raise ValueError("A method or file order changed the product")
                if trial.published != (pair == target_for(old, EDITS[graph.goal])):
                    raise ValueError("Physical acceptance did not distinguish the required edit")
                if submission["status"] == "published":
                    successes.append(trial.artifact_bytes + trial.operation_work - 12288)
    if (len(set(products.values())) != 4 or len(successes) != 2*len(graph.menu)
            or products[old] != task.observation()["candidate_sha256"]):
        raise ValueError("Product collision or missing old product")
    if graph.goal == 0:
        unchanged = fork(task)
        unchanged.apply([["publish"]])
        if not unchanged.published:
            raise ValueError("Stable asset needs repair")
        successes.append(0)
    if min(successes) != graph.distance(STAGED, 16):
        raise ValueError("Independent graph optimum disagrees with physical work")
    graph.distance.cache_clear()
    return trials


def check_registered(plan, directory):
    check_plan(plan)
    people = {p["lesson"]["owner"]: p for p in plan["acquisition"]}
    totals, widths = Counter(), Counter()
    for g in plan["schedule"]:
        subject = people[g["owner"]]
        old = tuple(subject["lesson"]["orders"])
        seed = subject["menu_seed"]
        menu = layout(seed, g)
        other = g["alternative"]
        signatures = {}
        for goal in g["goals"]:
            roots = directory / g["name"] / goal
            target = target_for(old, goal)
            panel = "copies" if g["panel"] == "copies" else "distinct"
            base = build(roots / "staging", subject["heldout"], seed, panel, g["width"], target)
            alias = base.case["anchor"]
            process(base, alias, old)
            base = at_review(base, "cold")
            fees = schedules(list(base.families), alias, other)[g["price"]]
            world = inspect(reprice(base, roots / "trial", fees), target)
            if world.check() != ("verified" if goal == "neither" else "mismatch"):
                raise ValueError("Incorrect pre-publication signal")
            signatures[goal] = blind_signature(base, world)
            graph = Graph(menu, old, goal)
            totals["physical_publication_checks"] += verify_world(world, old, graph)
            totals["planned_products"] += 1
            totals[goal] += 1
        if g["panel"] == "copies":
            totals["copy_controls"] += 1
            continue
        if signatures["east"] != signatures["west"] or signatures["east"] == signatures["neither"]:
            raise ValueError("Changed sides identifiable after masking both current contracts")
        totals["complementary_sets"] += 1
        widths[g["width"]] += 1
    if (totals["planned_products"], totals["complementary_sets"], totals["copy_controls"]) != (200, 56, 16):
        raise ValueError("Incomplete audit")
    return dict(study=plan["study"], plan_sha256=digest(canonical(plan)+b"\n"),
                scope="planned inputs only, independent of enrollment and observed decisions",
                model_calls=0, counts=dict(totals), complementary_by_width=dict(widths),
                unique_products_per_world=4, graph_matches_physical=True,
                east_west_identical_after_hiding_current_contracts=True)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as td:
        save(args.output, check_registered(load(args.plan), Path(td)))


if __name__ == "__main__":
    main()
