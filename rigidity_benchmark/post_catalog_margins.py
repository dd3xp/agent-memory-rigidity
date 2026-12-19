"""Exploratory, exact decomposition of the paired publication margins in v11."""
from argparse import ArgumentParser
from collections import Counter
from fractions import Fraction
from math import isclose
from pathlib import Path

from .post_catalog_design import STUDY, WORLDS
from .post_catalog_score import ARMS, contrast
from .runner import load, save

MISSES = ("read_only", "no_read_or_operation", "correct_unfinished", "wrong_unfinished")


def missed(path):
    """Describe what happened on a path that had not delivered after the second decision."""
    if path["immediate"]:
        raise ValueError("An immediate success cannot be a miss")
    if path["class"] == "no_operation":
        return "read_only" if path["workspace"] else "no_read_or_operation"
    if path["class"] not in MISSES:
        raise ValueError("Unrecognized path")
    return path["class"]


def stage(path):
    return "immediate" if path["immediate"] else "late" if path["exact"] else "undelivered"


def paired_margins(rows, n_histories):
    """Allocate each discordance once. Neither conditioning on a miss nor on recovery identifies effects."""
    counts = Counter(r["cohort"] for r in rows)
    if len(counts) != n_histories or len(counts) != len(set((r["cohort"], r["world"]) for r in rows)):
        raise ValueError("Expected one rule on the complete matched set")
    times, net, weights, operation_changes, examples = Counter(), Counter(), Counter(), Counter(), []
    for r in rows:
        h = r["cohort"]
        weight = Fraction(1, n_histories*counts[h])
        x, y = (r[a] for a in ARMS)
        if not r["matched"] or any(p["immediate"] and not p["exact"] for p in (x, y)):
            raise ValueError("Nonmatched pair or lost publication")
        times[stage(x), stage(y)] += 1
        for key in ("immediate", "exact"):
            effect = y[key]-x[key]
            net[key] += effect
            weights[key] += effect * weight
        for arm, path in zip(ARMS, (x, y)):
            if stage(path) == "late":
                direction = 1 if arm == "procedure" else -1
                net["late"] += direction
                weights["late"] += direction*weight
        operations = tuple(p["class"].split("_")[0] if not p["no_operation"] else "absent" for p in (x, y))
        operation_changes[operations] += 1
        diff = y["immediate"]-x["immediate"]
        if not diff:
            continue
        lag = x if diff == 1 else y
        reason = missed(lag)
        net[reason] += diff
        weights[reason] += diff*weight
        net[(reason, diff, lag["exact"])] += 1
        examples.append({"cohort": h, "level": r["level"], "first_slot": r["first_slot"],
                         "immediate_note_minus_facts": diff, "missing_path": reason,
                         "late_success_on_missing_path": lag["exact"], "wrong_first_on_immediate_path":
                             (y if diff == 1 else x)["wrong"]})
    for ledger in (net, weights):
        if (ledger["immediate"] != sum(ledger[k] for k in MISSES)
                or ledger["exact"] != ledger["immediate"] + ledger["late"]):
            raise ValueError("Incomplete partition")
    denominator = len(rows)
    return {
        "pairs": denominator,
        "times_facts_to_note": {a: {b: times[a, b] for b in ("immediate", "late", "undelivered")}
                                for a in ("immediate", "late", "undelivered")},
        "operation_facts_to_note": {a: {b: operation_changes[a, b] for b in ("correct", "wrong", "absent")}
                                    for a in ("correct", "wrong", "absent")},
        "net_counts": {k: net[k] for k in (*MISSES, "immediate", "late", "exact")},
        "history_mean": {k: float(weights[k]) if denominator else None
                         for k in (*MISSES, "immediate", "late", "exact")},
        "discordance": {k: {label: {"n": net[k, d, 0]+net[k, d, 1], "later_success": net[k, d, 1]}
                            for label, d in (("facts_only_immediate", -1), ("note_only_immediate", 1))}
                        for k in MISSES},
        "cells": examples,
    }


def decompose(rows, summary):
    primary = summary["primary"]
    if (summary["study"] != STUDY or contrast(rows) != primary
            or contrast(rows, "exact") != summary["secondary"]["exact"]):
        raise ValueError("Inputs from different studies")
    matched = {(h["cohort"], l) for h in primary["by_history"] for l in h["common_levels"]}
    if any(r["matched"] != ((r["cohort"], r["level"]) in matched) for r in rows):
        raise ValueError("Nonmatching support")
    result = {}
    for w in WORLDS:
        group = [r for r in rows if r["matched"] and r["world"] == w]
        if len(group) != len(matched):
            raise ValueError("Missing rule")
        out = paired_margins(group, primary["histories"])
        for key, item in (("immediate", primary), ("exact", summary["secondary"]["exact"])):
            expected = item["history_mean"][w]
            if group and not isclose(out["history_mean"][key], expected, abs_tol=1e-12):
                raise ValueError("History mean does not match registered endpoint")
        result[w] = out
    return {"study": STUDY, "exploratory": True, "matched_histories": primary["histories"], "rules": result}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("analysis", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, decompose(load(args.analysis/"assignments.json"), load(args.analysis/"summary.json")))
