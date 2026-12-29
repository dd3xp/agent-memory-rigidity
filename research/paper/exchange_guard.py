"""Exact counterfactual edit graphs for the released seven-stream tasks.

Run from the repository root. An edge edits a submitted vector. It is not a
second tool call and makes no assumption about the solver's search algorithm.
"""
from collections import Counter
from itertools import combinations
from math import inf

from rigidity_benchmark import awm64_design as design
from rigidity_benchmark import openness47_design as jobs
from rigidity_benchmark.practice_fees import Tariff


def enumerate_plans(job):
    """Enumerate subsets without the benchmark's bit-vector scoring code."""
    streams = sorted(job["streams"], key=lambda r: r["stream"])
    plans = {}
    for size in range(len(streams) + 1):
        for subset in combinations(range(len(streams)), size):
            count = sum(streams[i]["amount"] for i in subset)
            volume = sum(streams[i]["volume"] for i in subset)
            if count != job["target"] or abs(volume - job["center"]) > job["tolerance"]:
                continue
            vector = "".join("1" if i in subset else "0" for i in range(len(streams)))
            plans[vector] = sum(
                row["prices"]["filter_then_replay" if i in subset else "replay_then_filter"]
                for i, row in enumerate(streams)
            )
    if plans != jobs.feasible(job):
        raise ValueError("Independent costs disagree with the registered oracle")
    return plans


def exchanges(x, y):
    if x.count("1") != y.count("1"):
        raise ValueError("An exchange must preserve cardinality")
    return sum(a != b for a, b in zip(x, y, strict=True)) // 2


def landscape(plans, start, end):
    """Solve a minimax path problem on the strict-cost DAG, in topological order."""
    radius = {end: 0}
    paths = {end: 1}
    for v in sorted(plans, key=plans.get):
        if v == end:
            continue
        lower = [u for u in radius if plans[u] < plans[v]]
        radius[v] = min((max(exchanges(v, u), radius[u]) for u in lower), default=inf)
        paths[v] = sum(paths[u] for u in lower if exchanges(v, u) == 1)
    savings = [plans[start] - plans[v] for v in plans if exchanges(start, v) == 1]
    return {
        "min_exchange_radius": radius[start],
        "one_swap_chains": paths[start],
        "improving_neighbors": sum(delta > 0 for delta in savings),
        "best_one_swap_saving": max([0] + savings),
    }


def checked(condition):
    if not condition:
        raise ValueError("Task invariant changed")


def exchange_experiment():
    """Count legal swaps across every matched task and the reverse price direction."""
    groups = design.replica()["schedule"]
    results = {}
    for width in jobs.WIDTHS:
        cells = {k: Counter() for k in ("radius", "chains", "neighbors", "saving")}
        for group in groups:
            old, alt = [jobs.display(bits, group["names"]) for bits in (jobs.A, jobs.B)]
            before, after = [
                enumerate_plans(jobs.task(group, item=dict(width=width, changed=change)))
                for change in (False, True)
            ]
            checked(len(after) == width and before.keys() == after.keys())
            checked(all(before[p] + after[p] == 56 and p.count("1") == 3 for p in after))
            checked(before[old] == 22 and after[old] == 34)
            if width == 1:
                checked(alt not in after)
                continue
            checked(after[alt] == 22 and exchanges(old, alt) == 3)
            checked([p for p in after if after[p] <= 22] == [alt])
            checked([p for p in before if before[p] <= 22] == [old])
            changed = landscape(after, old, alt)
            reverse = landscape(before, alt, old)
            for key in ("min_exchange_radius", "one_swap_chains"):
                checked(changed[key] == reverse[key])
            for key, metric in (("radius", "min_exchange_radius"), ("chains", "one_swap_chains"),
                                ("neighbors", "improving_neighbors"), ("saving", "best_one_swap_saving")):
                cells[key][str(changed[metric])] += 1
        results[str(width)] = {"jobs": len(groups), **{k: dict(v) for k, v in cells.items()}}
    return results


def service_experiment(observed):
    """Reprice fixed route choices by replacing ONLY dispatch with its optimum."""
    rows = {}
    for key, fees in design.MENUS.items():
        price = Tariff(22, *fees)
        options = {
            service: [price.invoice(service, (i, j))
                      for i in range(8) for j in range(8) if service == "review" or i == j]
            for service in ("review", "bundle")
        }
        floor = {k: min(costs) for k, costs in options.items()}
        cell = observed["cells"][key]
        split = {}
        for arm in ("facts", "note"):
            n = cell[arm + "_delivered"]
            checked(n == observed["writers"] == cell[arm + "_review"] + cell[arm + "_bundle"])
            optimum = n * min(floor.values())
            branch = sum(cell[arm + "_" + k] * value for k, value in floor.items())
            paid = cell[arm + "_paid"]
            checked(optimum <= branch <= paid)
            split[arm] = dict(service=branch - optimum, routing=paid - branch, paid=paid)
        for k, outcome in [("service", "service_loss"), ("routing", "dispatch_loss"), ("paid", "bill")]:
            checked(split["note"][k] - split["facts"][k] == cell[outcome])
        rows[key] = dict(floors=floor, **split)
    return rows
