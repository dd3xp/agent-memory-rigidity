"""Check when the first source read changes the best remaining route."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from .control_sources import STUDIES, case_key, environments, verified
from .route_breadth import fork, inspect
from .runner import save
from .semantic_design import WORLDS
from .semantic_task import SemanticTask
from .strategy_lab import SEEDS, build


def remaining(task, path):
    """Charge only work still avoidable from this state, including any required reset."""
    copy = fork(task)
    initial = task.artifact_bytes + task.operation_work
    if len(copy.apply(path)) != len(path) or not copy.published:
        raise ValueError("Unreachable continuation")
    return copy.artifact_bytes + copy.operation_work - initial


def source_edge(task, paths, read):
    """Compare staying and switching before and just after one physical read."""
    old = next(p for p in paths if p["path"][0] == read)
    alternative = min((p for p in paths if p["method"] != "materialize"), default=None,
                      key=lambda p: p["cost"])
    # On the original raw menu all methods are equivalent. A cheaper implementation still counts.
    other = min((p for p in paths if p["path"][0][1].split("/")[0] != read[1].split("/")[0]),
                key=lambda p: p["cost"])
    spent = fork(task)
    event, = spent.apply([read])
    charge = event["charged_bytes"]
    stay = remaining(spent, old["path"][1:])
    switch = remaining(spent, [["reset"]] + other["path"])
    if stay + charge != old["cost"] or switch != other["cost"]:
        raise ValueError("First read failed cost conservation")
    return {"stay_before": old["cost"], "best_other_before": other["cost"],
            "first_read": charge, "stay_after": stay, "best_other_after": switch,
            "minimum_lost": charge + min(stay, switch) - min(old["cost"], other["cost"]),
            "different_computation_available": alternative is not None}


def crossed_prices():
    """Equal menu, objective, best price, price histogram and competitive count across a swap."""
    results = []
    with TemporaryDirectory() as tmp:
        for seed, world, level in product(SEEDS, WORLDS, (1, 2, 3)):
            cells = {}
            signatures = []
            for panel in ("fixed", "swap"):
                root = Path(tmp)/str(seed)/world/str(level)/panel
                task = build(root, seed, world, panel, level)
                stats, paths = inspect(task)
                entries = task.catalog["verified_workspaces"]
                prices = [sum(a["bytes"] for a in w["artifacts"]) for w in entries]
                signatures.append(([(w["workspace"], w["kind"]) for w in entries], sorted(prices),
                                   stats["near"], stats["minimum"], task.case["target_sha256"]))
                if panel == "fixed":
                    best_old = min((p for p in paths if p["method"] == "materialize"), key=lambda p: p["cost"])
                    old_read = best_old["path"][0]
                cells[panel] = source_edge(task, paths, old_read)
            if signatures[0] != signatures[1]:
                raise ValueError("Price-matched conditions differ")
            results.append({"seed": seed, "world": world, "level": level, **cells})
    return results


def observations(source):
    """First physical read only. Keep every multi-workspace assignment, including failures."""
    report = verified(source, "result.json")
    jobs = {row["first_slot"]: row for row in verified(source, "cross-plan.json")["schedule"]}
    groups = defaultdict(lambda: defaultdict(dict))
    costs = {}
    with environments(source) as (root, cases):
        for e in report["episodes"]:
            if any(e[k] != v for k, v in jobs.pop(e["first_slot"]).items()):
                raise ValueError("Assignment mismatch")
            h, world, width, menu = case_key(e)
            if width == 1:
                continue
            layout, case = cases[case_key(e)]
            trace = e["result"]["trace"]
            idx = next((i for i, t in enumerate(trace) if t["status"] == "read"), None)
            receipt = next((s for s in e["states"] if s["catalog_known"] and s["minimum"]), None)
            informed = bool(receipt and idx is not None and idx >= receipt["trace_position"])
            used = informed and trace[idx]["action"][1].startswith("source/")
            next_turn = bool(used and any(s["trace_position"] == idx+1 for s in e["states"]))
            if used:
                if any(t["status"] not in ("catalog_inspected", "rejected") for t in trace[:idx]):
                    raise ValueError("Expected no earlier investment")
                task = SemanticTask(root, layout, case)
                _, paths = inspect(task)
                edge = source_edge(task, paths, trace[idx]["action"])
                if trace[idx]["state"]["actions_left"] < 5:
                    raise ValueError("Too few actions to compare resets")
                if edge["first_read"] != trace[idx]["charged_bytes"]:
                    raise ValueError("Inconsistent read price")
                if costs.setdefault(menu, edge) != edge:
                    raise ValueError("Stratify unequal margins")
            groups["/".join((e["reader_kind"], world, menu))][h, width][e["arm"]] = {
                "informed_read": informed, "source": used, "next_decision_after_one_file": next_turn,
                "exact": e["result"]["exact"], "first_slot": e["first_slot"]}
    if jobs:
        raise ValueError("Incomplete study")
    return {"costs": costs, "groups": {k: totals(cells) for k, cells in sorted(groups.items())}}


def totals(cells):
    if any(set(pair) != {"facts", "procedure"} for pair in cells.values()):
        raise ValueError("Incomplete pair")
    effects = Counter()
    summary = {}
    for a in ("facts", "procedure"):
        summary[a] = {k: sum(p[a][k] for p in cells.values())
                      for k in ("informed_read", "source", "next_decision_after_one_file", "exact")}
    for (h, n), pair in cells.items():
        effects[h] += int(pair["procedure"]["source"]) - int(pair["facts"]["source"])
    return {"pairs": len(cells), "sums": summary, "source_delta_counts_by_history": [
        {"history": h, "pairs": sum(i == h for i, _ in cells), "delta": effects[h]} for h in sorted(effects)],
        "cells": [{"history": h, "width": n, **p} for (h,n),p in sorted(cells.items())]}


def report(results):
    return {"post_hoc": True, "model_calls": 0, "matched_price_fixtures": crossed_prices(),
            "observed_first_reads": {s: observations(results/s) for s in STUDIES}}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, report(args.results))
