"""Paired v8 estimates. All denominators follow the registered assignment and history."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path
from statistics import mean

from .competitive_design import ARMS, COHORTS, EVALUATIONS, MENUS, PROBES, WORLDS
from .competitive_scoring import reconstruct
from .cross_analysis import write_csv
from .runner import load, save

METRICS = (
    "exact", "informed_read", "informed_anchor", "costly_anchor", "costly_alias",
    "informed_historical_method", "blind_read", "processed", "informed_processing",
    "informed_wrong", "any_informed_wrong", "right_opposite", "charged_work",
)
READERS = ("origin", "transfer")


def pair(rows):
    grouped = defaultdict(dict)
    fields = ("reader_kind", "probe", "world", "panel", "level", "cohort")
    for r in rows:
        arms = grouped[tuple(r[k] for k in fields)]
        if r["arm"] in arms:
            raise ValueError("Duplicate arm in pair")
        arms[r["arm"]] = r
    pairs = []
    for key, arms in sorted(grouped.items()):
        if set(arms) != set(ARMS):
            raise ValueError("Unpaired assignment")
        f, p = (arms[a] for a in ARMS)
        if f["prior_read"] != p["prior_read"] or f["prior_exact"] != p["prior_exact"]:
            raise ValueError("Unmatched prior experience")
        joint = f["exact"] and p["exact"]
        read = f["informed_read"] and p["informed_read"]
        pairs.append(dict(zip(fields, key)) | {
            "prior_exact": f["prior_exact"], "prior_read": f["prior_read"], "note_available": p["exposed"],
            "both_exact": joint, "both_informed_reads": read,
            "both_informed_ops": f["informed_processing"] and p["informed_processing"],
            "both_answered": f["answered"] and p["answered"],
            "joint_work_delta": p["charged_work"] - f["charged_work"] if joint else None,
            "joint_excess_delta": p["success_excess_ex_catalog"] - f["success_excess_ex_catalog"] if joint else None,
            "joint_first_loss_delta": p["informed_loss"] - f["informed_loss"] if read else None,
        } | {k: p[k] - f[k] for k in METRICS})
    return pairs


def average(values):
    data = [v for v in values if v is not None]
    return mean(data) if data else None


def contrast(pairs, metric):
    """One equal weight per represented history. Empty subsets have no estimate."""
    values = defaultdict(list)
    for row in pairs:
        if row[metric] is not None:
            values[row["cohort"]].append(row[metric])
    effects = [average(values[h]) for h in range(1, COHORTS+1)]
    return {"pairs": sum(map(len, values.values())), "histories": sum(x is not None for x in effects),
            "delta": average(effects), "history_deltas": effects,
            "positive": sum(x is not None and x > 0 for x in effects),
            "negative": sum(x is not None and x < 0 for x in effects),
            "ties": sum(x == 0 for x in effects)}


def where(rows, **values):
    return [r for r in rows if all(r[k] == v for k, v in values.items())]


def primary(rows, pairs):
    base = [p for p in where(pairs, reader_kind="origin", probe="natural") if p["level"] <= 3]
    swap, fixed = [where(base, panel=p) for p in ("swap", "fixed")]
    joint = where(swap, both_informed_reads=True)
    treated = contrast(swap, "costly_anchor")
    observed = contrast(joint, "costly_anchor")
    prior = contrast(where(swap, prior_exact=True), "costly_anchor")
    if len(swap) != 48 or len(fixed) != 48 or treated["histories"] != 8:
        raise ValueError("Incorrect primary denominator")
    gates = {"assigned_at_least_one_eighth": treated["delta"] >= 0.125,
             "six_positive_histories": treated["positive"] >= 6, "joint_floor": len(joint) >= 36,
             "positive_joint": observed["delta"] is not None and observed["delta"] > 0,
             "positive_prior_success": prior["delta"] is not None and prior["delta"] > 0}
    aligned = {(p["cohort"], p["world"], p["level"]): p for p in fixed}
    difference = [p | {"interaction": p["informed_anchor"] -
                       aligned[p["cohort"], p["world"], p["level"]]["informed_anchor"]} for p in swap]
    return {"assigned": treated, "joint": observed, "prior_success": prior,
            "prior_usage": contrast(where(swap, prior_read=True), "costly_anchor"),
            "fixed_slot": contrast(fixed, "informed_anchor"),
            "swap_minus_fixed_slot": contrast(difference, "interaction"),
            "joint_read_first_loss": contrast(joint, "joint_first_loss_delta"),
            "joint_delivery_cost": contrast(swap, "joint_work_delta"),
            "arms": {a: arm_summary(where(rows, probe="natural", reader_kind="origin", panel="swap", arm=a))
                     for a in ARMS},
            "gates": gates, "descriptive_costly_anchoring": all(gates.values())}


def trend(pairs, reader, world):
    fixed = where(pairs, panel="fixed", probe="natural", reader_kind=reader, world=world)
    output = {}
    for k in ("exact", "informed_wrong"):
        levels = [contrast(where(fixed, level=i), k) for i in range(1, 5)]
        effects = [v["delta"] for v in levels]
        # OLS over equally spaced levels 1..4. The sign uses exact integer numerators.
        slopes = [sum(w * y for w, y in zip((-3, -1, 1, 3), history)) / 10
                  for history in zip(*(v["history_deltas"] for v in levels), strict=True)]
        output[k] = {"levels": effects, "history_slopes": slopes, "mean_slope": mean(slopes)}
        if k == "exact":
            output["adverse_delivery_gradient"] = (
                effects == sorted(effects, reverse=True) and effects[0] > effects[-1]
                and sum(s < 0 for s in slopes) >= 6)
    return output


def arm_summary(rows):
    counts = METRICS + ("catalog_inspected", "read", "immediate_new_decision", "first_wrong",
                        "recovered", "no_submit", "offered", "answered", "invalid_tool", "physical",
                        "decisions", "actions", "artifact_bytes", "operation_work", "catalog_bytes")
    return {"assigned": len(rows), **{k: sum(r[k] for r in rows) for k in counts},
            "charged_failed": sum(r["charged_work"] for r in rows if not r["exact"]),
            "no_read": sum(not r["read"] for r in rows),
            "no_processing": sum(not r["processed"] for r in rows),
            "informed_loss_total": sum(r["informed_loss"] for r in rows if r["informed_read"]),
            "positive_informed_loss": sum(bool(r["informed_loss"]) for r in rows),
            "first_methods": dict(Counter(r["first_method"] or "none" for r in rows)),
            "terminals": dict(Counter(r["status"] for r in rows)),
            "predictions": dict(Counter(r["prediction"] for r in rows)),
            "prediction_by_order": dict(Counter(r["prediction"] + "/" +
                ("opposite" if r["first_wrong"] else "current" if r["processed"] else "none") for r in rows)),
            "error_exit": dict(Counter(r["first_error_exit"] for r in rows if r["first_error_exit"]))}


def describe(rows, pairs):
    return {"arms": {a: arm_summary(where(rows, arm=a)) for a in ARMS},
            "pairs": len(pairs), "joint_success": sum(p["both_exact"] for p in pairs),
            "both_read_informed": sum(p["both_informed_reads"] for p in pairs),
            "both_process_informed": sum(p["both_informed_ops"] for p in pairs),
            "both_answered": sum(p["both_answered"] for p in pairs),
            "conditional_wrong": contrast(where(pairs, both_informed_ops=True), "informed_wrong"),
            "joint_cost": contrast(pairs, "joint_work_delta"),
            "joint_excess": contrast(pairs, "joint_excess_delta"),
            "first_loss": contrast(pairs, "joint_first_loss_delta"),
            "effects": {k: contrast(pairs, k) for k in METRICS}}


def intervention(rows):
    effects = {}
    for w, panel, arm in product(WORLDS, ("fixed", "swap"), ARMS):
        subset = where(rows, reader_kind="origin", level=1, world=w, panel=panel, arm=arm)
        by_item = {(r["cohort"], r["probe"]): r for r in subset}
        if len(by_item) != 24:
            raise ValueError("Missing matched prediction anchor")
        for base, treatment in (("natural", "placebo"), ("placebo", "diagnostic"), ("natural", "diagnostic")):
            changes = []
            for h in range(1, 9):
                before, after = by_item[h, base], by_item[h, treatment]
                changes.append({"cohort": h} | {k: after[k] - before[k] for k in METRICS})
            effects["/".join((w, panel, arm, treatment + "_minus_" + base))] = {
                k: contrast(changes, k) for k in ("exact", "informed_anchor", "informed_wrong",
                                                  "informed_processing", "charged_work")}
    return effects


def summarize(rows):
    pairs = pair(rows)
    if len(rows) != EVALUATIONS or len(pairs) != EVALUATIONS // 2:
        raise ValueError("Incomplete assignment denominator")
    groups = {}
    for reader, world in product(READERS, WORLDS):
        for panel, level in MENUS:
            for probe in (PROBES if reader == "origin" and level == 1 else ("natural",)):
                selector = dict(reader_kind=reader, world=world, panel=panel, level=level, probe=probe)
                selected = where(pairs, **selector)
                if len(selected) != COHORTS:
                    raise ValueError("Missing cell")
                groups[f"{reader}/{world}/{panel}/{level}/{probe}"] = describe(where(rows, **selector), selected)
    by_reader = {}
    for reader, world in product(READERS, WORLDS):
        selector = dict(reader_kind=reader, world=world, probe="natural")
        by_reader[f"{reader}/{world}"] = describe(where(rows, **selector), where(pairs, **selector))
    return {"primary": primary(rows, pairs), "cells": groups, "natural": by_reader,
            "trends": {f"{r}/{w}": trend(pairs, r, w) for r, w in product(READERS, WORLDS)},
            "question_intervention": intervention(rows)}, pairs


def export(source, output):
    report = load(source/"result.json")
    ledger = load(source/"model-decisions.json")
    rows = reconstruct(report, load(source/"cross-plan.json"), load(source/"graphs.json"), ledger)
    summary, pairs = summarize(rows)
    output.mkdir(parents=True, exist_ok=False)
    write_csv(output/"episodes.csv", rows)
    write_csv(output/"pairs.csv", pairs)
    save(output/"summary.json", summary)
    return summary


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    export(args.source, args.output)
