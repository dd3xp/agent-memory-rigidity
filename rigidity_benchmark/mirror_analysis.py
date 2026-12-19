"""Summarize matched mirror quartets without treating a missing inspection as a failed intervention."""
from argparse import ArgumentParser
from collections import Counter
from csv import DictWriter
from pathlib import Path

from .competitive_design import identity
from .mirror_design import BLOCKS, CELLS, STUDY
from .mirror_replay import reconstruct
from .mirror_score import ARMS, contrast, extract, openness, paired_grid
from .post_catalog_analysis import BINARY, KEYS, METRICS, path_features, world_summary
from .runner import load, save

LABELS = ("block", "learned", "current", "cell", "stable_rule")


def assignments(report, graphs):
    rows = extract(report)
    matched = paired_grid(rows)
    cases = {identity(c): c for c in graphs["evaluation"]}
    for r, e in zip(rows, report["episodes"], strict=True):
        case = cases[identity(e)]
        old = report["histories"][r["cohort"]-1]["old_tasks"]
        r.update(matched=(r["block"], r["level"]) in matched,
                 anchor=case["anchor"], prefix_work=e["prefix"]["charged_work"],
                 old_exact=sum(t["exact"] for t in old),
                 old_anchor_success=sum(t["exact"] and t["workspace"] == case["anchor"] for t in old))
        if r["gate"] == "eligible":
            for a in ARMS:
                fork = e["continuations"][a]
                r[a].update(path_features(e["prefix"], fork, case))
                cut = fork["second_end"] - len(e["prefix"]["trace"])
                trace = fork["result"]["trace"]
                late_reject = any(t.get("reason") == "incorrect_release" for t in trace[cut:])
                direct = (r[a]["repaired"] and [t["status"] for t in trace[cut:]] == ["materialized", "published"])
                r[a].update(first_rejection=2 if r[a]["rejected"] else 3 if late_reject else None,
                            direct_repair=int(direct))
    return sorted(rows, key=lambda r: (r["block"], r["level"], r["cell"]))


def paths(rows):
    """Joint transitions, keeping missing operations separate from either kind of first order."""
    out = Counter()
    for r in rows:
        f, p = (r[a] for a in ARMS)
        def kind(x):
            return "absent" if x["no_operation"] else "wrong" if x["wrong"] else "correct"
        def phase(x):
            return "immediate" if x["immediate"] else "late" if x["exact"] else "undelivered"
        change = kind(f)+"_to_"+kind(p)
        out[change] += 1
        out[phase(f)+"_to_"+phase(p)] += 1
        if f["operation"] and p["operation"] and f["wrong"] != p["wrong"]:
            out[change+"_same_first_workspace"] += f["workspace"] == p["workspace"]
            out[change+"_same_operation"] += f["operation"] == p["operation"]
    return {"transitions": dict(out), **{a: {
        "direct_repairs": sum(r[a]["direct_repair"] for r in rows),
        "first_rejection": dict(Counter(str(r[a]["first_rejection"]) for r in rows)),
        "incremental_work": sum(r[a]["work"] for r in rows),
    } for a in ARMS}}


def acquisition_summary(report, rows):
    detail = []
    for h in report["histories"]:
        old = h["old_tasks"]
        first = [next((s["action"][1] for s in t["trace"] if s["status"] == "materialized"), None)
                 for t in old]
        r = next(r for r in rows if r["cohort"] == h["cohort"])
        detail.append({k: h[k] for k in ("cohort", "learned", "block")} | {
            "first_orders": first, "published": [t["exact"] for t in old],
            "final_orders": [t["final_order"] for t in old],
            "successful_anchor": r["old_anchor_success"], "note_accepted": h["write"]["accepted"]})
    acquired = [b for b in range(1, BLOCKS+1) if
                sum(h["note_accepted"] and all(h["published"]) for h in detail if h["block"] == b) == 2]
    return {"histories": detail, "both_acquired": acquired}


def directional(primary, wrong, moves, menus):
    delivery = primary["block_mean"]
    error = wrong["block_mean"]
    def net(cell, key):
        return moves[cell]["transitions"].get(key, 0)
    complete = menus["changed_effects"]
    return {
        "bidirectional_delivery": None if not delivery else (
            delivery["current_A"] > 1e-12 and delivery["current_B"] > 1e-12
            and delivery["AB"] < -1e-12 and delivery["BA"] < -1e-12),
        "bidirectional_error": None if not error else (
            error["current_A"] < -1e-12 and error["current_B"] < -1e-12
            and all(error[k] > 1e-12 and net(k, "correct_to_wrong") > net(k, "wrong_to_correct")
                    for k in ("AB", "BA"))),
        "upper_lower_decline": {k: v["upper_minus_lower"] < 0 if menus["complete_blocks"] else None
                                for k, v in complete.items()},
        "benefit_to_harm": {k: v["lower"] > 0 > v["upper"] if menus["complete_blocks"] else None
                            for k, v in complete.items()},
    }


def analyze(report, graphs):
    rows = assignments(report, graphs)
    training = acquisition_summary(report, rows)
    retained = [r for r in rows if r["block"] in training["both_acquired"]]
    cells = {c: [r for r in rows if r["cell"] == c] for c in CELLS}
    paths_matched = {k: paths([r for r in batch if r["matched"]]) for k, batch in cells.items()}
    costs = {"old": sum(t["charged_work"] for h in report["histories"] for t in h["old_tasks"]),
             "shared_prefixes": sum(r["prefix_work"] for r in rows),
             "single_continuations": sum(r["baseline_work"]-r["prefix_work"] for r in rows if "facts" not in r),
             **{a: sum(r[a]["work"] for r in rows if a in r) for a in ARMS}}
    costs["total"] = sum(costs.values())
    if costs["total"] != costs["old"] + sum(r["baseline_work"] for r in rows) + costs["procedure"]:
        raise ValueError("Repeated or missing prefix work")
    primary = contrast(rows)
    other = {k: contrast(rows, k) for k in BINARY if k != "immediate"}
    sensitivity = {k: contrast(retained, k) for k in BINARY}
    sensitivity["immediate"].pop("sharp_null")
    menus = openness(rows)
    return {
        "study": STUDY, "mode": report["mode"], "primary": primary, "secondary": other,
        "training": training, "acquired_subset": sensitivity,
        "cells": {k: world_summary(batch) for k, batch in cells.items()},
        "matched_paths": paths_matched, "openness": menus,
        "descriptive_patterns": directional(primary, other["wrong"], paths_matched, menus),
        "facts_baseline_exact": sum(r["baseline_exact"] for r in rows), "work": costs,
        "calls": report["decision_calls"], "physical": report["physical_model_requests"], "usage": report["usage"],
    }, rows


def export(source, destination):
    report, graphs = load(source/"result.json"), load(source/"graphs.json")
    reconstruct(report, graphs, load(source/"cross-plan.json"), load(source/"model-decisions.json"))
    summary, rows = analyze(report, graphs)
    destination.mkdir(parents=True, exist_ok=False)
    save(destination/"summary.json", summary)
    save(destination/"assignments.json", rows)
    columns = (*LABELS, *KEYS)
    metrics = (*METRICS, "first_rejection", "direct_repair")
    with (destination/"assignments.csv").open("x", encoding="utf8", newline="") as f:
        writer = DictWriter(f, [*columns, *(f"{a}_{m}" for a in ARMS for m in metrics)], lineterminator="\n")
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r[k] for k in columns}
                            | {f"{a}_{m}": r[a][m] for a in ARMS if a in r for m in metrics})
    return summary


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    result = export(args.source, args.destination)
    print({k: result["primary"][k] for k in ("blocks", "quartets", "block_mean")})
