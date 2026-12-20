"""Check order-only repairs of actual v28 submissions against real files and the graph."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from .competing_design import allowed_slots
from .diversity_repairs import alternatives
from .competing_public import restore
from .diversity_state import environment, sites
from .rebuild_state import EmptyGraph, products
from .runner import load, save
from .split_release import PAIRS, build


def check(source):
    plan = load(source/"plan.json")
    allowed_slots(plan)
    rows, _, _ = restore(plan, load(source/"actions.json"), load(source/"model-decisions.json"))
    groups = defaultdict(list)
    for row in rows:
        groups[row["group"], row["target"], row["width"]].append(row)
    by_owner = {g["name"]: g for g in plan["schedule"]}
    restored = {}
    counts = defaultdict(Counter)
    with TemporaryDirectory() as tmp:
        for (name, absolute, width), positions in groups.items():
            entry = by_owner[name]
            goal, old, seed = positions[0]["goal"], PAIRS[positions[0]["reference"]], entry["menu_seed"]
            folder = Path(tmp)/name/str(absolute)/str(width)
            target = PAIRS[absolute]
            rotation, = {r["rotation"] for r in positions}
            ref = build(folder/"base", entry["heldout"], seed, "distinct", 4, target)
            task = environment(folder/"files", ref, target, seed, width, rotation)
            graph = EmptyGraph(sites(seed, width, rotation), old, goal)
            hashes = products(task, old)
            for row in positions:
                args = alternatives(task, graph, old, hashes, row["commands"], row["outcome"])
                restored[row["slot"]] = args
                table = counts[row["arm"]]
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
