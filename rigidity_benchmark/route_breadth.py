"""Count executable, cost-competitive strategies after a physical catalog receipt."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from copy import copy
from itertools import permutations, product
from pathlib import Path
from tempfile import TemporaryDirectory

from .control_sources import STUDIES, environments
from .runner import save
from .semantic_design import CATALOG_FEE, COUNTS, MAX_TURNS, RECIPE, WORLDS
from .semantic_graph import cheapest_completion
from .semantic_task import SemanticTask
from .strategy_lab import MINIMUM, PANELS, SEEDS, build, method

THRESHOLDS = (100, 105, 110, 125)


def fork(task):
    """Share immutable inputs. Each branch owns its staged data and action log."""
    branch = copy(task)
    branch.trail = list(task.trail)
    branch.staged = dict(task.staged)
    return branch


def checked_catalog(task):
    if (not task.catalog or len(task.trail) != 1 or task.trail[0]["status"] != "catalog_inspected"
            or task.catalog_bytes != CATALOG_FEE or task.staged or task.published
            or task.actions_used != 1 or task.artifact_bytes or task.operation_work):
        raise ValueError("Expected just the initial catalog observation")
    catalog = task.catalog
    entries = catalog["verified_workspaces"]
    if (catalog["current_view_contract"] != task.case["contract"] or
            [w["workspace"] for w in entries] != task.case["active"]):
        raise ValueError("Catalog mismatch")
    for workspace in entries:
        items = task.families[workspace["workspace"]]
        listed = {row["artifact"]: (row["bytes"], row["coverage"]) for row in workspace["artifacts"]}
        expected = {name: (d["file"]["bytes"], d["coverage"]) for name, d in items.items()}
        if (listed != expected or len(listed) != len(workspace["artifacts"])
                or not 1 <= len(items) <= 2):
            raise ValueError("Unexpected artifact inventory")
        # The finite enumeration below assumes disjoint shards or an all-in-one file.
        fields = [k for d in items.values() for k in d["coverage"]]
        if len(set(fields)) != len(fields):
            raise ValueError("Overlapping shards need a different solver")
        op = method(fields)
        if task.__class__ is SemanticTask and op not in ("materialize", "bypass"):
            raise ValueError("Original interface does not support this operation")
        yield op, tuple(items)


def routes(task, *, actions=None, decisions=MAX_TURNS - 1):
    """Enumerate all irredundant paths on the checked small, non-overlapping menus.

    Reset destroys previous staging. A repeated read cannot add information, and
    only the last candidate reaches publication. Every optimum therefore uses
    one workspace, one read per required shard, and at most one processing step.
    Actual publication is checked for both orders and every read permutation.
    """
    remaining = task.graph_state()["actions_remaining"]
    budget = remaining if actions is None else actions
    if not 0 <= budget <= remaining or not 0 <= decisions <= MAX_TURNS - 1:
        raise ValueError("Invalid suffix budget")
    for op, shards in checked_catalog(task):
        needed = len(shards) + 1 + int(op != "bypass")
        if not decisions or needed > budget:
            continue
        for names in permutations(shards):
            reads = [["read", name] for name in names]
            for order in ([None] if op == "bypass" else RECIPE.values()):
                path = reads + ([[op, order]] if order else []) + [["publish"]]
                trial = fork(task)
                events = trial.apply(path)
                wanted = order is None or order == RECIPE[task.case["contract"]]
                if (len(events) != needed or trial.published != wanted or
                        trial.actions_used != task.actions_used + needed or method(trial.staged) != op or
                        (not wanted and events[-1].get("reason") != "incorrect_release")):
                    raise ValueError("Physical path or opposite-order check failed")
                if wanted:
                    cost = trial.artifact_bytes + trial.operation_work
                    yield {"method": op, "cost": cost, "actions": needed, "path": path}


def summary(paths):
    best = {}
    for p in paths:
        alg = p["method"]
        value = p["cost"], p["actions"]
        best[alg] = min(best.get(alg, value), value)
    minimum = min((cost for cost, _ in best.values()), default=None)
    removed = {k: min((v[0] for name, v in best.items() if name != k), default=None)
               for k, (cost, _) in best.items() if cost == minimum}
    return {
        "minimum": minimum, "after_removing_one_best": removed, "families": len(best),
        "near": {str(q): sum(cost*100 <= q*minimum for cost, _ in best.values()) for q in THRESHOLDS},
        "minima": {k: {"work": v[0], "actions": v[1]} for k, v in sorted(best.items())},
        "order_free": "bypass" in best, "permutations_published": len(paths),
    }


def inspect(task):
    task.apply([["inspect_catalog"]])
    paths = list(routes(task))
    if not paths:
        raise ValueError("Fixture is unreachable")
    stats = summary(paths)
    if task.__class__ is SemanticTask:
        # The original solver uses graph search with resets, not the normal form.
        best = cheapest_completion(task.layout, task.case, task.graph_state(), decisions_remaining=2)
        if (best["additional_work"], best["actions"]) != min((p["cost"], p["actions"]) for p in paths):
            raise ValueError("Original graph minimum differs")
    return stats, paths


def existing(source):
    groups = defaultdict(list)
    with environments(source) as (root, cases):
        for (h, world, width, menu), (layout, case) in sorted(cases.items()):
            task = SemanticTask(root, layout, case)
            stats, paths = inspect(task)
            if {p["path"][0][1].split("/")[0] for p in paths} != set(case["active"]):
                raise ValueError("Missing physical workspace")
            groups[world, menu, width].append((h, stats))
    result = []
    for (world, menu, width), cells in sorted(groups.items()):
        stats = cells[0][1]
        if any(s != stats for h, s in cells):
            raise ValueError("Cost differences across histories require stratification")
        result.append({"world": world, "menu": menu, "workspaces": width,
                       "histories": [h for h, _ in cells], **stats})
    return result


def fixtures():
    groups = defaultdict(list)
    checks = Counter()
    examples = {}
    with TemporaryDirectory() as temp:
        for panel, level, seed, world in product(PANELS, range(1, 5), SEEDS, WORLDS):
            directory = Path(temp) / panel / str(level) / str(seed) / world
            task = build(directory, seed, world, panel, level)
            stats, paths = inspect(task)
            if stats["minimum"] != MINIMUM or stats["order_free"] != (panel == "fixed_bypass"):
                raise ValueError("Optimum or shortcut availability changed")
            groups[panel, level].append((task.case["openness"], stats))
            checks.update(cells=1, published=len(paths), opposite_rejected=sum(p["method"] != "bypass" for p in paths))
            if panel == "graded" and seed == SEEDS[0] and level == 4:
                methods = {}
                for path in sorted(paths, key=lambda p: p["cost"]):
                    methods.setdefault(path["method"], path)
                examples[world] = {"target_sha256": task.case["target_sha256"], "paths": methods}
    result = []
    for (panel, level), cells in sorted(groups.items()):
        width, stats = cells[0]
        if not all(w == width and s["families"] == stats["families"] and
                   s["near"] == stats["near"] and s["permutations_published"] == stats["permutations_published"]
                   for w, s in cells):
            raise ValueError("Unexpected cell variation")
        result.append({"panel": panel, "level": level, "workspaces": width,
                       "near": stats["near"], "families": stats["families"],
                       "cells": [{"seed": seed, "world": world, **s}
                                 for (seed, world), (_, s) in zip(product(SEEDS, WORLDS), cells, strict=True)]})
    return {"checks": dict(checks), "panels": result, "examples": examples}


def report(results):
    return {"model_calls": 0, "post_hoc": True, "catalog_work_excluded": CATALOG_FEE,
            "threshold_percent": list(THRESHOLDS), "physical_inputs": list(SEEDS),
            "widths": list(COUNTS), "original_menus": {s: existing(results/s) for s in STUDIES},
            "synthetic": fixtures()}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, report(args.results))
