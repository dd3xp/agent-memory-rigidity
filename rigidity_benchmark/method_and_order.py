"""Exploratory method versus order attribution in two separate public cohorts."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from itertools import permutations
from pathlib import Path

from .availability_public import restore as availability
from .availability_state import AvailabilityGraph
from .incumbent_control import equal_menu
from .rebuild_public import restore as cold
from .rebuild_state import EmptyGraph
from .runner import load, save
from .selective_control import target_for
from .selective_graph import METHODS


def final_product(row):
    """Exclude direct publication and any new computation never submitted."""
    out = row["outcome"]
    path = out["path"]
    if out["submitted"] is None:
        return "absent", "none", None
    if len(path) == 1 and path[0]["action"] == "publish":
        return "direct", "none", None
    if (len(path) < 4 or path[-1]["action"] != "publish" or path[-2]["status"] != "materialized"
            or out["submitted"] != path[-2]["edit"] or len(row["commands"]) != len(path)):
        raise ValueError("Last computation does not match the submitted product")
    op, *args = row["commands"][-2].split()
    if op != path[-2]["action"] or op not in METHODS or len(args) != 2:
        raise ValueError("Unknown final method")
    flag = "learned" if op == METHODS[0] else "alternative"
    return flag, op, tuple(args)


def substitute(row, source, group, menu, pair):
    """Use a fresh minimal route at each workspace. Keep or correct the final orders."""
    old = tuple(source["lesson"]["orders"])
    goal = row["goal"]
    target = target_for(old, goal)
    binary = "_" in row["arm"]
    graph = (AvailabilityGraph if binary else EmptyGraph)(menu, old, goal)
    args = [row["arm"].endswith("_keep")] if binary else []
    counts = Counter()
    actual = row["outcome"]
    for key, (op, price, _) in menu.items():
        for order in permutations(("0", "1")):
            for name, chosen in (("submitted", pair), ("correct", target)):
                batch = [f"read {key}/{n}" for n in order] + [" ".join([op, *chosen]), "publish"]
                outcome = graph.evaluate("execute", batch, *args)
                if (price != 5888 or outcome["work"] != 12288 or
                        outcome["delivered"] != (chosen == target) or
                        name == "submitted" and outcome["submitted"] != actual["submitted"]):
                    raise ValueError("Unmatched route, charge or order")
                counts[name] += int(outcome["delivered"])
                counts["routes"] += 1
    graph.distance.cache_clear()
    if (counts["correct"] != 2*group["width"] or
            counts["submitted"] != counts["correct"]*actual["delivered"]):
        raise ValueError("Unexpected success after method change")
    return counts["routes"]


def rate_table(entries):
    grouped = defaultdict(Counter)
    for x in entries:
        kind = x["method_group"]
        grouped[kind]["n"] += 1
        grouped[kind][x["product"]] += 1
    return dict(n=len(entries), final=dict(grouped))


def describe(records):
    subsets = defaultdict(list)
    by_scene = defaultdict(list)
    counts = Counter()
    for x in records:
        condition = "stable" if x["goal"] == "neither" else "changed"
        for key in (condition, condition+"_w"+str(x["width"]), condition+"_"+x["arm"],
                    condition+"_h"+str(x["history"]), condition+"_first_"+x["first_read"],
                    condition+"_last_"+x["method"]):
            subsets[key].append(x)
        if condition == "changed":
            by_scene[x["group"], x["goal"]].append(x)
    for scene in by_scene.values():
        rates = []
        for category in ("learned", "alternative"):
            group = [x["product"] == "correct" for x in scene if x["method_group"] == category]
            if group:
                rates.append(sum(group)/len(group))
        if len(rates) == 2:
            a, b = rates
            counts["both_used"] += 1
            counts["learned_higher" if a > b else "tied" if a == b else "alternative_higher"] += 1
    return dict(records=records, summaries={k: rate_table(v) for k,v in subsets.items()},
                within_scene=dict(counts), counterfactual_paths=sum(x["routes"] for x in records))


def audit(folder, reader):
    plan = load(folder/"plan.json")
    rows, _, _ = reader(plan, load(folder/"actions.json"), load(folder/"model-decisions.json"))
    groups = {g["name"]: g for g in plan["schedule"]}
    records = []
    for row in rows:
        g = groups[row["group"]]
        if g["width"] == 1 or row["arm"] == "record":
            continue
        menu = equal_menu(plan["acquisition"][g["owner"]-1]["menu_seed"], g)
        if len({m[0] for m in menu.values()}) != g["width"]:
            raise ValueError("Repeated menu methods")
        out = row["outcome"]
        first = next((x["site"] for x in out["path"] if x["status"] == "read"), None)
        start = "none" if first is None else "learned" if first == "old" else "alternative"
        category, method, pair = final_product(row)
        paths = 0
        if pair is not None:
            source = plan["acquisition"][g["owner"]-1]
            paths = substitute(row, source, g, menu, pair)
            if out["delivered"] != (pair == target_for(tuple(source["lesson"]["orders"]), row["goal"])):
                raise ValueError("Wrong target product")
        result = ("correct" if out["delivered"] else "unsubmitted" if out["submitted"] is None
                  else "old" if out["submitted"] == "neither" else "other")
        records.append(dict(slot=row["slot"], history=g["owner"], group=g["name"], width=g["width"],
                            arm=row["arm"], goal=row["goal"], first_read=start, method_group=category,
                            method=method, product=result, work=out["work"], routes=paths))
    return describe(records)


def derive(cold_folder, checked_folder):
    return dict(exploratory=True, model_calls=0, widths=[2, 3, 4],
                v23=audit(cold_folder, cold), v24=audit(checked_folder, availability))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("cold", type=Path)
    parser.add_argument("checked", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, derive(args.cold, args.checked))
