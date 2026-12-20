"""Can a note-specific mistake also be tied to a lost baseline delivery?

This is a retrospective feasibility check on v28. Its no-history position
does not supply a common bank of historical records, unlike the proposal.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path

from .order_fields import graph_of
from .runner import load, save
from .split_release import PAIRS


def lost_direction(baseline, east, west):
    """One fixed baseline and two competing sources, with no post-treatment exclusion."""
    if not baseline:
        return 0
    signs = {2: 1, 1: -1}  # order XOR target, East and West respectively
    return signs.get(east, 0) - signs.get(west, 0)


def decision(graph, target, action, out):
    commands = action["commands"]
    if graph.evaluate(action["terminal"], commands) != out:
        raise ValueError("Changed held-out trace")
    graph.distance.cache_clear()
    path = out["path"]
    order, route = None, None
    if len(path) >= 2 and path[-2]["status"] == "materialized" and path[-1]["action"] == "publish":
        if len(path) != len(commands) or commands[-1] != "publish":
            raise ValueError("Unexecuted submission")
        method, *args = commands[-2].split()
        order = PAIRS.index(tuple(args)) ^ target
        route = (tuple(commands[:-2]), method, out["work"])
    if (order == 0) != out["delivered"]:
        raise ValueError("Delivery is not grounded in a computed product")
    return dict(slot=action["slot"], delivered=out["delivered"], order=order, route=route)


def contribution(block):
    base = block["none"]
    success = base["delivered"]
    result = Counter(n=1, baseline=int(success), matched=int(block["matched"]["delivered"]),
                     matched_gains=int(not success and block["matched"]["delivered"]),
                     matched_losses=int(success and not block["matched"]["delivered"]))
    for arm, own in (("east", 2), ("west", 1)):
        trial = block[arm]
        if not success and trial["delivered"]:
            result["gains"] += 1
        if success and not trial["delivered"]:
            outcome = {own: "own", own ^ 3: "other", 3: "double", None: "absent"}[trial["order"]]
            result["losses"] += 1
            result[outcome] += 1
            if base["route"] is not None and base["route"] == trial["route"]:
                result["identical_"+outcome] += 1
    result["signed"] = lost_direction(success, block["east"]["order"], block["west"]["order"])
    if result["signed"] != result["own"] - result["other"]:
        raise ValueError("Signed losses do not balance")
    return result


def screen(source):
    if source.name != "release-v28-competing":
        raise ValueError("This feasibility check belongs only to v28")
    plan, actions, paths = (load(source/p) for p in ("plan.json", "actions.json", "analysis/paths.json"))
    schedule = ((g, r) for g in plan["schedule"] for r in g["sequence"])
    blocks = defaultdict(dict)
    for (group, row), action in zip(schedule, actions["decisions"], strict=True):
        key = group["owner"], row["width"], row["target"]
        arm = row["arm"]
        if row["slot"] != action["slot"] or arm in blocks[key]:
            raise ValueError("Broken assignment")
        if arm in ("east", "west") and row["source_order"] ^ row["target"] != {"east": 2, "west": 1}[arm]:
            raise ValueError("Broken source direction")
        graph, target = graph_of(28, plan, group, row)
        blocks[key][arm] = decision(graph, target, action, paths[row["slot"]])
    total, panels, widths, cells = Counter(), defaultdict(Counter), defaultdict(Counter), []
    if len(blocks) != 32 or len(paths) != 160:
        raise ValueError("Missing held-out world")
    for (panel, width, target), block in sorted(blocks.items()):
        if set(block) != {"none", "matched", "both", "east", "west"}:
            raise ValueError("Incomplete control block")
        counts = contribution(block)
        total.update(counts)
        panels[panel].update(counts)
        widths[width].update(counts)
        cells.append(dict(panel=panel, width=width, target=target, counts=dict(counts),
                          slots={arm: r["slot"] for arm, r in block.items()}))
    return dict(post_hoc=True, model_calls=0, no_history_baseline=True, source=source.name,
                denominator=2*total["n"], total=total, panels=panels, widths=widths, cells=cells)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, screen(args.source))
