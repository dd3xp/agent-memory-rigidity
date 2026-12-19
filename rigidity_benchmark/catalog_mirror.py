"""A zero-model counterexample to identifying what a note changed with one training rule."""
from argparse import ArgumentParser
from copy import deepcopy
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .runner import save
from .semantic_design import CONTRACT, RECIPE, OPERATION_FEE
from .strategy_lab import MINIMUM, build, offers

# Environment names describe the absolute contracts in versions 8–11.
# In the mirror, stability depends on the equality of training and current contracts.
PHYSICAL = {"A": "stable", "B": "changed"}
POLICIES = ("facts", "repeat_history", "fixed_A")
LEVELS = (1, 2, 3, 4)


def choose_menu(block):
    start = 7135700 + 1000*block
    for seed in range(start, start+1000):
        if offers(seed, "fixed", 1)[block] == ("materialize", MINIMUM):
            return seed
    raise ValueError("No suitable fixed menu")


def actions(task, workspace):
    return [["read", key] for key in task.families[workspace]]


def publish(task, order):
    task.apply([["materialize", order], ["publish"]])


def run_path(inspected, workspace, old_order, policy, defer):
    task = deepcopy(inspected)
    current = RECIPE[task.catalog["current_view_contract"]]
    commands = actions(task, workspace)
    if policy == "facts":
        choice = None if defer else current
    elif policy == "repeat_history":
        choice = old_order
    elif policy == "fixed_A":
        choice = RECIPE[CONTRACT[PHYSICAL["A"]]]
    else:
        raise ValueError("Unregistered script")
    if choice is not None:
        commands += [["materialize", choice], ["publish"]]
    task.apply(commands)
    immediate = task.published
    boundary = len(task.trail)
    if not immediate:
        publish(task, current)
    if not task.published:
        raise ValueError("Failed to use the last available decision")
    result = task.result("published")
    error = choice is not None and choice != current
    if result["charged_work"] != inspected.catalog_bytes + MINIMUM + OPERATION_FEE * error:
        raise ValueError("Unexpected graph charge")
    return {"immediate": int(immediate), "wrong": int(error), "work": result["charged_work"],
            "final": int(task.published), "path_sha256": digest(canonical([boundary, result]))}


def old_experience(root, block, menu, label):
    """Read and solve two old releases under the same rule using the actual tool graph."""
    workspace = f"w{block}"
    orders = []
    for index in (1, 2):
        task = build(root/f"old-{block}-{label}-{index}", 9136000+10*block+index,
                     PHYSICAL[label], "fixed", 1, menu_seed=menu)
        task.apply([["inspect_catalog"]])
        order = RECIPE[task.catalog["current_view_contract"]]
        task.apply(actions(task, workspace) + [["materialize", order], ["publish"]])
        if not task.published:
            raise ValueError("Old release did not succeed")
        orders.append(task.recipe)
    if len(set(orders)) != 1:
        raise ValueError("Old orders differed")
    return orders[0]


def screen(root):
    paths = []
    for block in range(8):
        menu = choose_menu(block)
        old = {rule: old_experience(root, block, menu, rule) for rule in PHYSICAL}
        for level in LEVELS:
            environments = {new: build(root/f"new-{block}-{level}-{new}", 9136003+10*block,
                                       PHYSICAL[new], "fixed", level, menu_seed=menu) for new in PHYSICAL}
            x, y = environments.values()
            if x.families != y.families or x.case["target_sha256"] == y.case["target_sha256"]:
                raise ValueError("Mirror requires matching inputs and distinct targets")
            for new, task in environments.items():
                task.apply([["inspect_catalog"]])
                for label, order in old.items():
                    outputs = {k: run_path(task, f"w{block}", order, k, bool(block % 2)) for k in POLICIES}
                    if (outputs["repeat_history"] == outputs["fixed_A"]) != (label == "A"):
                        raise ValueError("Policies must agree only for training rule A")
                    paths.append({"block": block+1, "level": level, "acquired": label,
                                  "current": new, "stable": label == new, **outputs})
    stats = {}
    for label in PHYSICAL:
        subset = [r for r in paths if r["acquired"] == label]
        paired = {}
        for policy in POLICIES[1:]:
            d = {}
            for relation, stable in (("stable", True), ("changed", False)):
                cells = [r for r in subset if r["stable"] == stable]
                d[relation] = {k: mean(r[policy][k]-r["facts"][k] for r in cells)
                               for k in ("immediate", "wrong", "work", "final")}
            d["interaction"] = d["stable"]["immediate"]-d["changed"]["immediate"]
            paired[policy] = d
        stats[label] = {"n": len(subset), "policies": paired,
                        "identical_paths": sum(r["repeat_history"] == r["fixed_A"] for r in subset)}
    return {"mode": "offline_synthetic", "model_calls": 0, "prior_releases": 32, "blocks": 8,
            "cells": len(paths), "paths": 3*len(paths), "results": stats,
            "delta": "script minus facts, deterministic paths only",
            "all_paths_sha256": digest(canonical(paths))}


def run():
    with TemporaryDirectory() as temp:
        return screen(Path(temp))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    save(parser.parse_args().output, run())
