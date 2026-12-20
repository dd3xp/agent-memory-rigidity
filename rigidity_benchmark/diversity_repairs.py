"""Check order-only repairs of actual v26 submissions against real files and the graph."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from .diversity_design import allowed_slots, target_for
from .diversity_public import restore
from .diversity_state import environment, sites
from .rebuild_state import EmptyGraph, measure, products
from .runner import load, save
from .split_control import edit_mask
from .split_release import PAIRS, STREAMS, build


def alternatives(task, graph, old, hashes, commands, outcome):
    """Retain the entire route, changing only two arguments of its last computation."""
    if outcome["submitted"] is None:
        return None
    path = outcome["path"]
    if (not commands or commands[-1] != "publish" or len(commands) != len(path)
            or path[-2]["status"] != "materialized" or path[-1]["action"] != "publish"):
        raise ValueError("No terminal computation and publication")
    method, east, west = commands[-2].split()
    other = next(k for k, v in graph.menu.items() if v[2] == "alternative")
    items = {}
    for pair in PAIRS:
        trial = [*commands[:-2], " ".join((method, *pair)), "publish"]
        real = measure(task, old, other, "execute", trial, hashes)
        if (real != graph.evaluate("execute", trial) or real["work"] != outcome["work"]
                or real["path"][:-2] != path[:-2] or len(real["path"]) != len(path)
                or real["submitted"] != edit_mask(old, pair)):
            raise ValueError("Route, work, product or path drift")
        if pair == (east, west) and real != outcome:
            raise ValueError("Original submission did not reproduce")
        items[pair] = real
    targets = [pair for pair, r in items.items() if r["delivered"]]
    if targets != [target_for(old, outcome["goal"])] or (east, west) not in items:
        raise ValueError("Non-unique repair or missing factual path")
    arguments = [side for side, a, b in zip(STREAMS, (east, west), targets[0], strict=True) if a != b]
    if not arguments and not outcome["delivered"]:
        raise ValueError("False repair")
    return dict(method=method, goal=outcome["goal"], original=outcome["submitted"], work=outcome["work"],
                steps=len(path), change=arguments, evaluated=len(items))


def check(source):
    plan = load(source/"plan.json")
    allowed_slots(plan)
    rows, _, _ = restore(plan, load(source/"actions.json"), load(source/"model-decisions.json"))
    groups = defaultdict(list)
    for row in rows:
        groups[row["group"], row["goal"], row["width"]].append(row)
    by_owner = {g["name"]: plan["acquisition"][g["owner"]-1] for g in plan["schedule"]}
    restored = {}
    counts = defaultdict(Counter)
    with TemporaryDirectory() as tmp:
        for (name, goal, width), pair in groups.items():
            entry = by_owner[name]
            old, seed = tuple(entry["lesson"]["orders"]), entry["menu_seed"]
            folder = Path(tmp)/name/goal/str(width)
            target = target_for(old, goal)
            rotation, = {r["rotation"] for r in pair}
            ref = build(folder/"base", entry["heldout"], seed, "distinct", 4, target)
            task = environment(folder/"files", ref, target, seed, width, rotation)
            graph = EmptyGraph(sites(seed, width, rotation), old, goal)
            hashes = products(task, old)
            for row in pair:
                args = alternatives(task, graph, old, hashes, row["commands"], row["outcome"])
                restored[row["slot"]] = args
                table = counts[("stable" if goal == "neither" else "changed")+"_"+row["arm"]]
                if args is None:
                    table["unpublished"] += 1
                elif args["change"]:
                    table["incorrect"] += 1
                    table["both" if len(args["change"]) == 2 else args["change"][0]] += 1
                    table["original_work"] += args["work"]
                    table["already_minimum_work"] += int(args["work"] == 12288)
                else:
                    table["accepted"] += 1
            graph.distance.cache_clear()
    return dict(model_calls=0, outcomes=len(rows), groups=dict(counts), actions=restored,
                variants_including_observed=sum(r["evaluated"] for r in restored.values() if r))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, check(args.source))
