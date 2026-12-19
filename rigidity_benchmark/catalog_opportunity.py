"""Can both worlds enter a prospective post-inspection trial? Offline v10 denominators."""
from argparse import ArgumentParser
from collections import Counter
from itertools import product
from pathlib import Path

from research.build_reuse import digest
from .repair_design import COHORTS, LEVELS, STUDY
from .runner import load, save
from .semantic_design import CONTRACT, MAX_ACTIONS, RECIPE, WORLDS


def inspected(states, trace):
    """Use only the first decision and the state before the next call."""
    if (len(states) < 2 or states[1]["trace_position"] != 1 or not trace
            or trace[0]["status"] != "catalog_inspected" or trace[0]["action"] != ["inspect_catalog"]):
        return False
    s = states[1]
    if (s["turn"] != 2 or not s["catalog_known"] or s["actions_remaining"] != MAX_ACTIONS - 1
            or s["workspace"] is not None or s["candidate"] != "none"):
        raise ValueError("Unexpected state after inspection")
    return True


def first_decision(world, events):
    """Mutually exclusive outcomes, preserving even an early error corrected in the same call."""
    first = next((t["action"][1] for t in events if t["status"] == "materialized"), None)
    delivered = any(t["status"] == "published" for t in events)
    if not first:
        if delivered:
            raise ValueError("Publication without materialization from an empty workspace")
        return "no_operation"
    if first not in RECIPE.values():
        raise ValueError("Unknown operation order")
    order = "correct" if first == RECIPE[CONTRACT[world]] else "wrong"
    return order + ("_published" if delivered else "_unfinished")


def measure(report):
    if report["study"] != STUDY or report["mode"] != "model":
        raise ValueError("Expected measured v10 results")
    expected = set(product(range(1, COHORTS + 1), LEVELS, WORLDS))
    eligible = {}
    for e in report["episodes"]:
        key = e["cohort"], e["level"], e["world"]
        if key not in expected:
            raise ValueError("Unexpected or repeated assignment")
        expected.remove(key)
        trace = e["prefix"]["trace"]
        if inspected(e["states"], trace):
            eligible[key] = first_decision(e["world"], trace[1:])
    if expected:
        raise ValueError("Missing assigned task")
    counts = Counter(w for h, level, w in eligible)
    cells = []
    for h, level in product(range(1, COHORTS + 1), LEVELS):
        found = {w: eligible.get((h, level, w)) for w in WORLDS}
        cells.append({"cohort": h, "level": level, "matched": all(found.values()), **found})
    matched = [row for row in cells if row["matched"]]
    histories = Counter(row["cohort"] for row in matched)
    return {
        "study": STUDY, "analysis": "post hoc opportunity and facts-only outcomes at decision two",
        "new_model_calls": 0, "eligible": counts, "matched": len(matched), "histories": len(histories),
        "by_level": [sum(row["level"] == i for row in matched) for i in LEVELS],
        "outcomes_on_matched": {w: Counter(row[w] for row in matched) for w in WORLDS}, "cells": cells,
    }


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    output = measure(load(args.source))
    save(args.output, output | {"source_sha256": digest(args.source.read_bytes())})
