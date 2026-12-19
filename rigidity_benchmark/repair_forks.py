"""Offline controlled continuations at a real rejected release, with no sampled suffix.

Only facts-arm prefixes qualify. The prefix generator ends at the rejection, so this
control can be reused before either continuation has been collected.
"""
from argparse import ArgumentParser
from collections import Counter
from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .competitive_design import identity
from .competitive_episode import completion
from .cross_analysis import safe_step
from .rejection_paths import CURRENT, OLD, V9
from .runner import load, save
from .semantic_design import MAX_TURNS, OPERATION_FEE
from .strategy_lab import build


def rejected_state(task, turns_left):
    """A genuine informed wrong-order operation followed by a rejected submission."""
    trail = task.trail
    if (task.case["world"] != "changed" or task.catalog is None or task.published
            or turns_left != 1 or task.graph_state()["candidate"] != "wrong"
            or not trail or trail[-1].get("reason") != "incorrect_release"
            or trail[-1]["action"] != ["publish"] or trail[-1]["status"] != "rejected"):
        return False
    ops = [a for a in trail if a["status"] == "materialized"]
    return (len(ops) == 1 and ops[0]["action"][1] == OLD
            and ops[0]["state"]["workspace"] == task.workspace
            and completion(task, turns_left) == {"actions": 2, "additional_work": OPERATION_FEE})


def decisions_before_last(episode):
    """Discard all commands and outputs from the last decision before eligibility checks."""
    if episode["arm"] != "facts" or episode["world"] != "changed" or episode["probe"] != "natural":
        return None
    states = episode["states"]
    if len(states) < MAX_TURNS:
        return None
    bounds = [s["trace_position"] for s in states[:MAX_TURNS]]
    if bounds[0] != 0 or bounds != sorted(bounds):
        raise ValueError("Invalid decision boundary")
    prefix = episode["result"]["trace"][:bounds[-1]]
    if not prefix or prefix[-1].get("reason") != "incorrect_release":
        return None
    return [prefix[a:b] for a, b in zip(bounds, bounds[1:])]


def rebuild(task, batches):
    """Replay only visible events. Check information and feasibility before the operation."""
    for index, events in enumerate(batches):
        if any(e["status"] == "materialized" for e in events):
            if task.catalog is None or completion(task, MAX_TURNS - index) is None:
                return False
        if events:
            commands = [e["action"] for e in events]
            if events[-1].get("reason") == "invalid_batch" and commands[-1] == ["publish"]:
                commands.append(["reset"])
            if [safe_step(e) for e in task.apply(commands)] != events:
                raise ValueError("Public prefix differs from reconstructed physical events")
    return rejected_state(task, MAX_TURNS - len(batches))


def fork(task):
    if not rejected_state(task, 1):
        raise ValueError("No comparable rejection")
    variants = []
    for entry, recipe in product(task.catalog["verified_workspaces"], (OLD, CURRENT)):
        name = entry["workspace"]
        same = name == task.workspace
        inputs = [] if same else [["reset"]] + [["read", a["artifact"]] for a in entry["artifacts"]]
        commands = inputs + [[entry["kind"], recipe], ["publish"]]
        copy = deepcopy(task)
        expected = OPERATION_FEE + (0 if same else sum(f["bytes"] for f in entry["artifacts"]))
        events = copy.apply(commands)
        actual = copy.operation_work + copy.artifact_bytes - task.operation_work - task.artifact_bytes
        if (len(events) != len(commands) or actual != expected or copy.published != (recipe == CURRENT)
                or events[-2]["status"] != "materialized" or copy.workspace != name
                or (not copy.published and events[-1].get("reason") != "incorrect_release")):
            raise ValueError("Continuation does not identify order independently of route")
        variants.append({"workspace": name, "order": recipe, "published": copy.published,
                         "additional_work": actual, "actions": len(events), "stayed": same})
    if len(variants) != 16 or len({(v["workspace"], v["order"]) for v in variants}) != 16:
        raise ValueError("Expected eight workspaces crossed with two orders")
    return variants


def verify(source):
    check = load(source / "verification.json")
    for f in ("graphs.json", "result.json"):
        if (check["status"] != "passed" or
                digest((source / f).read_bytes()) != check["public_projection_and_analysis"][f]["sha256"]):
            raise ValueError("Source projection mismatch")
    report, graphs = load(source / "result.json"), load(source / "graphs.json")
    if report["study"] != V9 or graphs["study"] != V9:
        raise ValueError("Expected v9")
    remaining = {identity(c): c for c in graphs["evaluation"] if c["world"] == "changed"}
    if len(remaining) != 112:
        raise ValueError("Incomplete menu")
    cases = []
    with TemporaryDirectory() as tmp:
        for episode in report["episodes"]:
            if episode["arm"] != "facts" or episode["world"] != "changed":
                continue
            k = identity(episode)
            case = remaining.pop(k)
            batches = decisions_before_last(episode)
            if batches is None:
                continue
            task = build(Path(tmp)/case["folder"], case["records_seed"], case["world"],
                         case["panel"], case["level"], menu_seed=case["menu_seed"])
            if case["families"] != task.families or any(case[key] != v for key, v in task.case.items()):
                raise ValueError("Physical release changed")
            if not rebuild(task, batches):
                continue
            cases.append({"cohort": k[0], "panel": k[2], "level": k[3], "block": case["block"],
                          "first_slot": episode["first_slot"], "workspace": task.workspace,
                          "prefix_sha256": digest(canonical(batches)), "continuations": fork(task)})
    if remaining:
        raise ValueError("Missing facts arm")
    paths = [v for c in cases for v in c["continuations"]]
    return {"source": V9, "mode": "offline", "model_calls": 0, "assignments": 112,
            "eligible": len(cases), "cohorts": len({c["cohort"] for c in cases}),
            "blocks": len({c["block"] for c in cases}),
            "by_menu": dict(Counter(f"{c['panel']}/{c['level']}" for c in cases)),
            "paths": len(paths), "successful": sum(v["published"] for v in paths),
            "corrected_in_place": sum(v["stayed"] and v["published"] for v in paths),
            "moved_and_repeated_failures": sum(not v["stayed"] and v["order"] == OLD
                                                and not v["published"] for v in paths),
            "cases": sorted(cases, key=lambda c: c["first_slot"])}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    save(args.output, verify(args.source))
