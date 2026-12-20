"""Which contract, if any, would accept each unchanged final action batch?"""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from research.build_reuse import digest
from . import incumbent_design, reminder_design
from .incumbent_control import equal_menu
from .runner import load, save
from .selective_graph import EDITS, Graph


SIBLING = {"east": "west", "west": "east"}
DESIGNS = {d.STUDY: d for d in (incumbent_design, reminder_design)}


def witness(menu, orders, request, actual):
    """Change the acceptance predicate only. Never ask the agent for a new decision."""
    results = {}
    for goal in EDITS:
        graph = Graph(menu, orders, goal)
        try:
            result = graph.evaluate(request["terminal"], request["commands"])
        finally:
            graph.distance.cache_clear()
        results[goal] = result
    accepted = [g for g, r in results.items() if r["delivered"]]
    if len(accepted) > 1 or results[actual["goal"]] != actual:
        raise ValueError("Nonunique product or original trajectory mismatch")
    # The checker observes the product only at terminal publication. Assert that
    # it changes no preceding transitions, action costs or execution length.
    paths = set()
    for r in results.values():
        paths.add(tuple((e["action"], e["cost"], "check" if e["action"] == "publish" else e["status"],
                         e.get("edit"), e.get("site")) for e in r["path"]))
    if len(paths) != 1:
        raise ValueError("Contract changed execution before publication")
    target = accepted[0] if accepted else None
    return dict(accepted_by=target, direct=request["commands"] == ["publish"],
                efficient=actual["efficient"], work=actual["work"])


def summarize(blocks):
    counts = Counter()
    for block in blocks:
        stable = block["neither"]
        direct = stable["direct"]
        if direct and stable["accepted_by"] != "neither":
            raise ValueError("Unchanged product failed the stable check")
        counts["stable_direct"] += direct
        counts["stable_correct"] += stable["accepted_by"] == "neither"
        pair = []
        for goal, swapped in SIBLING.items():
            answer = block[goal]
            target = answer["accepted_by"]
            if target == goal:
                category = "own"
            elif target == swapped:
                category = "opposite"
            elif target == "neither":
                category = "old_direct" if answer["direct"] else "old_indirect"
            elif target == "both":
                category = "both_edited"
            elif target is None:
                category = "no_delivery"
            else:
                raise ValueError("Unknown acceptance predicate")
            pair.append(category)
            counts[category] += 1
        counts["both_changes_correct"] += pair == ["own", "own"]
        counts["both_changes_direct"] += pair == ["old_direct", "old_direct"]
        counts["stable_direct_both_changes_correct"] += direct and pair == ["own", "own"]
        counts["optimal_all_three"] += all(block[goal]["efficient"] for goal in ("neither", *SIBLING))
        counts["direct_all_three"] += direct and pair == ["old_direct", "old_direct"]
    n = 2*len(blocks)
    classes = ("own", "opposite", "old_direct", "old_indirect", "both_edited", "no_delivery")
    partition = {key: counts.pop(key, 0) for key in classes}
    if sum(partition.values()) != n:
        raise ValueError("Expected both changed tasks from every menu")
    net = partition["own"] - partition["opposite"]
    return dict(menus=len(blocks), changed=n, acceptance=partition, menu_counts=dict(counts),
                own_minus_opposite=net, own_minus_opposite_rate=net/n if n else None)


def derive(source):
    plan = load(source/"plan.json")
    design = DESIGNS[plan["study"]]
    design.check_plan(plan)
    actions = load(source/"actions.json")
    paths = load(source/"analysis/paths.json")
    if (actions["study"] != plan["study"]
            or [r["owner"] for r in actions["enrolled"]] != list(range(1, design.OWNERS+1))):
        raise ValueError("Unexpected history roster")
    eligible = {h["owner"] for h in actions["enrolled"] if h["staged"]}
    data, stream = [], iter(actions["decisions"])
    for group in plan["schedule"]:
        if group["owner"] not in eligible:
            continue
        history = plan["acquisition"][group["owner"]-1]
        menu = equal_menu(history["menu_seed"], group)
        items = {a: {} for a in design.ARMS}
        for task in group["sequence"]:
            req = next(stream, None)
            slot, goal = task["slot"], task["goal"]
            if not req or req["slot"] != slot or slot not in paths or paths[slot]["goal"] != goal:
                raise ValueError("Unmatched action")
            result = witness(menu, history["lesson"]["orders"], req, paths.pop(slot))
            items[task["arm"]][goal] = dict(slot=slot, **result)
        data.append(dict(group=group["name"], width=group["width"], owner=group["owner"], arms=items))
    end = object()
    if paths or next(stream, end) is not end or len(data) != 4*len(eligible):
        raise ValueError("Unassigned decisions")

    def summary(rows):
        return {arm: summarize([r["arms"][arm] for r in rows]) for arm in design.ARMS}

    return dict(study=plan["study"], exploratory=True, model_calls=0,
                input_sha256={name: digest((source/name).read_bytes()) for name in
                              ("plan.json", "actions.json", "analysis/paths.json")},
                blocks=data, all=summary(data),
                width={str(i): summary([x for x in data if x["width"] == i]) for i in range(1, 5)},
                history={str(i): summary([x for x in data if x["owner"] == i]) for i in sorted(eligible)})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    save(args.output, derive(args.source))
