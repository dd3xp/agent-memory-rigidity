"""Exploratory deployment contrast for v11/v12, with identical fallbacks outside the note gate."""
from argparse import ArgumentParser
from collections import Counter
from itertools import product
from pathlib import Path

from .mirror_design import BLOCKS, CELLS, LEVELS, STUDY as MIRROR
from .post_catalog_design import COHORTS, STUDY as CATALOG, WORLDS
from .runner import load, save


def policies(r):
    """A policy can differ only after an eligible lookup when there is an accepted note."""
    f = (r["baseline_exact"], r["baseline_work"])
    gated = r["gate"] == "eligible"
    if any((a in r) != gated for a in ("facts", "procedure")):
        raise ValueError("Unobserved continuation or assignment outside the gate")
    if gated:
        factual = r["facts"]
        if f != (factual["exact"], r["prefix_work"] + factual["work"]):
            raise ValueError("Facts path or prefix cost disagrees")
    if not (gated and r["note_available"]):
        return f, f
    note = r["procedure"]
    return f, (note["exact"], r["prefix_work"] + note["work"])


def summarize(rows):
    pairs = [policies(r) for r in rows]
    joint = [(f, p) for f, p in pairs if f[0] and p[0]]
    n = len(pairs)
    if not n:
        raise ValueError("Empty policy sample")
    out = {"assigned": n, "gates": dict(Counter(r["gate"] for r in rows)),
           "offered": sum(r["gate"] == "eligible" and r["note_available"] for r in rows),
           "joint_deliveries": len(joint),
           "losses": sum(f[0] > p[0] for f, p in pairs),
           "gains": sum(f[0] < p[0] for f, p in pairs)}
    for i, key in enumerate(("facts", "offer")):
        out[key] = {"delivered": sum(pair[i][0] for pair in pairs),
                    "work": sum(pair[i][1] for pair in pairs),
                    "joint_work": sum(pair[i][1] for pair in joint)}
    out["delivery_delta"] = (out["gains"] - out["losses"]) / n
    out["work_delta"] = out["offer"]["work"] - out["facts"]["work"]
    return out


def evaluate(study, rows):
    if study == MIRROR:
        unit, direction, cells, count = "block", "cell", CELLS, BLOCKS
    elif study == CATALOG:
        unit, direction, cells, count = "cohort", "world", WORLDS, COHORTS
    else:
        raise ValueError("Unknown design")
    expected = set(product(range(1, count+1), cells, LEVELS))
    if len(rows) != len(expected) or {(r[unit], r[direction], r["level"]) for r in rows} != expected:
        raise ValueError("Need every originally assigned task exactly once")
    report = {}
    for k in cells:
        group = [r for r in rows if r[direction] == k]
        report[k] = {"all": summarize(group),
                     "levels": [summarize([r for r in group if r["level"] == l]) for l in LEVELS]}
    return {"study": study, "exploratory": True, "cells": report, "total": summarize(rows),
            "target": "Offer the note only after voluntary inspection when a note exists. Otherwise use the "
                      "same actual facts path in both policies. No estimate of forced exposure.",
            "work": "Environment work per policy including the common prefix once per task. Do not add "
                    "the two policies to infer experimental spend. Joint work conditions on both successes."}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("analysis", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    s = load(args.analysis / "summary.json")
    save(args.output, evaluate(s["study"], load(args.analysis / "assignments.json")))
