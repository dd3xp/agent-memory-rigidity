"""Test the grading predicate and two repair opportunities on the finite graph."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path

from .incumbent_control import equal_menu
from .rebuild_design import ARMS, GOALS
from .rebuild_public import restore
from .rebuild_state import EmptyGraph, LEFT
from .runner import load, save
from .selective_graph import EMPTY, EDITS, ORDER


def absolute(orders, edit):
    if edit is None:
        return None
    flip = EDITS.index(edit)
    return tuple(ORDER[ORDER.index(o) ^ ((flip >> i) & 1)] for i, o in enumerate(orders))


def label(pair):
    if pair is None:
        return "missing"
    return "".join("RS" if order == ORDER[0] else "SR" for order in pair)


def replay(graph, commands):
    """Work, statuses and a product state at each executed edge."""
    state, path = EMPTY, []
    for command in commands or []:
        status, cost, state = graph.step(state, command)
        path.append((command, status, cost, state))
        if status in ("published", "rejected"):
            break
    return path


def trace(graph, commands, observed):
    """Only the requested target changes. Hold filled commands and order fixed."""
    original = replay(graph, commands)
    goal = EDITS[graph.goal]
    if ([(r[1], r[2]) for r in original] != [(e["status"], e["cost"]) for e in observed["path"]]
            or observed["goal"] != goal):
        raise ValueError("Scoring graph and path disagree")
    winners = []
    for spec in EDITS:
        trial = replay(EmptyGraph(graph.menu, graph.orders, spec), commands)
        if (len(trial) != len(original) or
                any(a != b and (a[0] != "publish" or a[2:] != b[2:]) for a, b in zip(trial, original))):
            raise ValueError("Grading predicate changed an earlier event")
        if trial and trial[-1][1] == "published":
            winners.append(spec)
    product = observed["submitted"]
    if winners != ([] if product is None else [product]):
        raise ValueError("Ambiguous product or fabricated submission")
    result = dict(old=label(graph.orders), target=label(absolute(graph.orders, goal)),
                  actual=label(absolute(graph.orders, product)), accepts=winners,
                  order_arguments_replaced=None, same_work_fix=False, extra_operation=None)
    if product is None or product == goal:
        return result
    if original[-2][1] != "materialized" or len(original) != len(commands):
        raise ValueError("No effective final computation")
    replacement = list(commands)
    method = replacement[-2].split()[0]
    correct = absolute(graph.orders, goal)
    replacement[-2] = " ".join([method, *correct])
    trial = replay(graph, replacement)
    if (trial[-1][1] != "published" or trial[:-2] != original[:-2] or len(trial) != len(original)
            or [r[2] for r in trial] != [r[2] for r in original]):
        raise ValueError("The substitution failed or changed the cost")
    remaining = LEFT - (len(original)-1)
    extra = graph.distance(original[-2][3], remaining)
    if extra != (512 if remaining >= 2 else None):
        raise ValueError("Unexpected finite repair distance")
    if extra is not None:
        inserted = [*commands[:-1], replacement[-2], "publish"]
        fixed = replay(graph, inserted)
        if (len(inserted) > LEFT or fixed[:-2] != original[:-1] or fixed[-1][1] != "published"
                or sum(x[2] for x in fixed) != observed["work"] + extra):
            raise ValueError("Extra operation was infeasible")
    result.update(order_arguments_replaced=(graph.goal ^ EDITS.index(product)).bit_count(),
                  same_work_fix=True, extra_operation=extra)
    return result


def response_pattern(products):
    if set(products) != set(GOALS):
        raise ValueError("Missing direction")
    if None in products.values():
        return "incomplete"
    if all(products[k] == k for k in GOALS):
        return "all_correct"
    if len(set(products.values())) == 1:
        return "fixed_old" if products["neither"] == "neither" else "fixed_other"
    return "varies"


def audit(plan, rows):
    owners = {p["lesson"]["owner"]: p for p in plan["acquisition"]}
    groups = {g["name"]: g for g in plan["schedule"]}
    witnesses, profiles = {}, defaultdict(dict)
    totals, old, target = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
    for row in rows:
        name = row["group"]
        g = groups[name]
        p = owners[g["owner"]]
        arm, goal = row["arm"], row["goal"]
        graph = EmptyGraph(equal_menu(p["menu_seed"], g), p["lesson"]["orders"], goal)
        slot = row["slot"]
        witness = trace(graph, row["commands"], row["outcome"])
        graph.distance.cache_clear()
        key = ("stable" if goal == "neither" else "changed") + "_" + arm
        if slot in witnesses or goal in profiles[name, arm]:
            raise ValueError("Decision already checked")
        witnesses[slot] = witness
        profiles[name, arm][goal] = row["outcome"]["submitted"]
        agg = totals[key]
        agg["all"] += 1
        agg["sent"] += int(bool(witness["accepts"]))
        agg["accepted"] += int(row["outcome"]["delivered"])
        if witness["same_work_fix"]:
            agg["single" if witness["order_arguments_replaced"] == 1 else "double"] += 1
            agg["insert" if witness["extra_operation"] is not None else "no_room"] += 1
        old[key+"_"+witness["old"]][witness["actual"]] += 1
        target[key+"_"+witness["target"]][witness["actual"]] += 1
    menu = defaultdict(dict)
    patterns = {a: Counter() for a in ARMS}
    for (name, arm), products in profiles.items():
        tag = response_pattern(products)
        menu[name][arm] = tag
        patterns[arm][tag] += 1
    for agg in totals.values():
        if agg["sent"] - agg["accepted"] != agg["single"] + agg["double"] or (
                agg["sent"] - agg["accepted"] != agg["insert"] + agg["no_room"]):
            raise ValueError("Repair ledger differs from rejection total")
    return dict(checked=len(witnesses), predicates=4*len(witnesses), totals=totals,
                by_old_order=old, by_target_order=target, patterns=patterns,
                menus=menu, decisions=witnesses)


def diagnose(source, output):
    plan = load(source/"plan.json")
    rows, _, _ = restore(plan, load(source/"actions.json"), load(source/"model-decisions.json"))
    save(output, audit(plan, rows))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    diagnose(args.source, args.output)
