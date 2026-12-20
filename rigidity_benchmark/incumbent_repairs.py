"""Exploratory graph witnesses. Hypothetical changes never modify actual scores."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path

from .incumbent_control import equal_menu
from .incumbent_public import restore
from .runner import load, save
from .selective_graph import Graph, ORDER


def one_edit(graph, commands, result):
    """Change just one executed computation, preserving every read, method, fee and submission."""
    witnesses = []
    for i, edge in enumerate(result["path"]):
        if edge["status"] != "materialized":
            continue
        op, *prior = commands[i].split()
        for pair in product(ORDER, repeat=2):
            if list(pair) == prior:
                continue
            modified = commands.copy()
            modified[i] = " ".join((op, *pair))
            replay = graph.evaluate("execute", modified)
            if replay["delivered"]:
                if replay["work"] != result["work"] or len(replay["path"]) != len(result["path"]):
                    raise ValueError("A claimed vocabulary-only repair changed the work")
                witnesses.append(dict(action=i+1, initial_edit=edge["edit"],
                                      changed_arguments=sum(x != y for x, y in zip(pair, prior, strict=True))))
    if len(witnesses) > 1:
        raise ValueError("Only one final computation and one recipe can win")
    return witnesses[0] if witnesses else None


def diagnose(graph, terminal, commands):
    """Recover only what can be fixed by editing the batch before the agent sends it."""
    result = graph.evaluate(terminal, commands)
    if result["delivered"]:
        return dict(category="delivered")
    if terminal != "execute":
        return dict(category="no_valid_batch", terminal=terminal)
    if commands == ["publish"]:
        if result["minimum"] != 12288 or result["goal"] == "neither":
            raise ValueError("Unexpected rejection of the previously staged product")
        return dict(category="direct_rejection", minimum_restart_work=result["minimum"])
    edit = one_edit(graph, commands, result)
    if edit:
        return dict(category="change_recipe", **edit)
    last = result["path"][-1]
    if last["status"] == "rejected":
        return dict(category="other_rejection", action=last["action"])
    if last["remaining"] is None:
        return dict(category="infeasible_suffix")
    if last["remaining"] == 0:
        if not graph.evaluate("execute", commands+["publish"])["delivered"]:
            raise ValueError("Inconsistent zero-cost suffix")
        return dict(category="append_publish", extra_work=0)
    return dict(category="paid_suffix", extra_work=last["remaining"])


def analyze(plan, rows):
    groups = {g["name"]: g for g in plan["schedule"]}
    counts = defaultdict(Counter)
    details = {}
    pairs = defaultdict(Counter)
    for start in range(0, len(rows), 2):
        left, right = sorted(rows[start:start+2], key=lambda r: r["arm"])
        if (left["arm"] != "facts" or right["arm"] != "note" or left["goal"] != right["goal"]
                or left["group"] != right["group"]):
            raise ValueError("Not a matched pair")
        group = groups[left["group"]]
        source = plan["acquisition"][group["owner"]-1]
        graph = Graph(equal_menu(source["menu_seed"], group), source["lesson"]["orders"], left["goal"])
        state = "stable" if left["goal"] == "neither" else "changed"
        labels = []
        for r in (left, right):
            item = diagnose(graph, r["outcome"]["terminal"], r["commands"])
            details[r["slot"]] = item
            labels.append(item["category"])
            counts[state+"_"+r["arm"]][item["category"]] += 1
        pairs[state][tuple(labels)] += 1
        graph.distance.cache_clear()
    return dict(decisions=details, counts=counts, pairs={s: [
        dict(facts=f, note=n, pairs=c) for (f, n), c in sorted(matrix.items())
    ] for s, matrix in pairs.items()})


def derive(source, output):
    plan = load(source/"plan.json")
    rows, scores, _ = restore(plan, load(source/"actions.json"), load(source/"model-decisions.json"))
    if scores != load(source/"analysis/scores.json"):
        raise ValueError("Unexpected registered scores")
    save(output/"repairs.json", analyze(plan, rows))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    derive(args.source, args.output)
