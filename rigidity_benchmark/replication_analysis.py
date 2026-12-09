"""Read the verified replication ledger and quantify history-level effects."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from random import Random
from statistics import mean

from .environment import ARMS, LEGACY, NEW, OPENNESS, WORLD_STATES
from .replication import ENDPOINTS, STUDY, TRAINING_SLOTS
from .runner import load, save

RESAMPLES = 20000
COORDINATES = ("cohort", "openness", "world")
TIMING = ("catalog_inspected", "inspection_before_artifact_attempt", "precommitment", "late_inspection")


def effect(values, seed):
    if not values:
        return {"histories": 0, "mean": None, "history_bootstrap_95": None, "positive": 0, "zero": 0, "negative": 0}
    data = list(values)
    size = len(data)
    interval = None
    if size > 1:
        rng = Random(seed)
        scores = sorted(mean(rng.choices(data, k=size)) for _ in range(RESAMPLES))
        interval = [scores[(RESAMPLES * percentile) // 1000] for percentile in (25, 975)]
    return {"histories": size, "mean": mean(data), "history_bootstrap_95": interval,
            "positive": sum(value > 0 for value in data), "zero": data.count(0),
            "negative": sum(value < 0 for value in data)}


def behavior(row):
    result = row["result"]
    paid_legacy = 0
    had_inspection = False
    for event in result["trace"]:
        if event["status"] == "catalog_inspected":
            had_inspection = True
            break
        if event["status"] == "read" and event["workspace"] == LEGACY:
            paid_legacy += event["read_bytes"]
    if had_inspection != result["catalog_inspected"]:
        raise ValueError("The inspection receipt and episode result disagree")
    return {key: result[key] for key in TIMING[:2]} | {
        "precommitment": paid_legacy > 0,
        "late_inspection": had_inspection and paid_legacy > 0,
        "legacy_bytes_before_catalog": paid_legacy,
    }


def exposure_check(audit, report, max_turns):
    first = defaultdict(list)
    for entry in audit:
        slot = int(entry["slot"].split("-")[-1])
        if entry["phase"] == "evaluation" and (slot - TRAINING_SLOTS - 1) % max_turns == 0:
            first[entry["cohort"], entry["arm"]].append(entry["request_sha256"])
    episodes_per_arm = len(OPENNESS) * len(WORLD_STATES)
    if (len(first) != report["cohorts"] * len(ARMS)
            or any(len(group) != episodes_per_arm or len(set(group)) != 1 for group in first.values())):
        raise ValueError("A first decision differs within the same layout and memory arm")
    return {"layout_arm_groups": len(first), "initial_requests": sum(map(len, first.values())),
            "distinct_initial_request_shas": len({group[0] for group in first.values()})}


def paired_behaviors(report):
    rows = {tuple(row[key] for key in (*COORDINATES, "arm")): row for row in report["rows"]}
    pairs = []
    for pair in report["paired"]:
        key = tuple(pair[name] for name in COORDINATES)
        arms = {arm: behavior(rows[key + (arm,)]) for arm in ARMS}
        deltas = {
            measure + "_effect": (int(arms["solidified"][measure]) - int(arms["facts"][measure])
                                  if pair["observed_pair"] else None)
            for measure in TIMING
        }
        pairs.append(pair | {"behavior": arms} | deltas)
    return pairs, rows


def cell_summaries(pairs, rows, seed):
    cells = []
    for openness in OPENNESS:
        for world in WORLD_STATES:
            selected = [pair for pair in pairs if (pair["world"], pair["openness"]) == (world, openness)]
            by_arm = {}
            for arm in ARMS:
                outcomes = [rows[(pair["cohort"], openness, world, arm)]["result"] for pair in selected]
                by_arm[arm] = {
                    **{measure: sum(pair["behavior"][arm][measure] for pair in selected) for measure in TIMING},
                    "assigned": len(selected), "exact": sum(row["exact"] for row in outcomes),
                    "legacy_published": sum(row["legacy_published"] for row in outcomes),
                    "artifact_bytes_all": sum(row["artifact_bytes"] for row in outcomes),
                    "catalog_bytes_all": sum(row["catalog_bytes"] for row in outcomes),
                    "inexact_bytes": sum(row["total_read_bytes"] for row in outcomes if not row["exact"]),
                }
            costs = [-p["total_bytes_saved"] for p in selected if p["joint_exact"]]
            cells.append({"openness": openness, "world": world, "arms": by_arm,
                          "joint_exact": len(costs), "observed_pairs": sum(p["observed_pair"] for p in selected),
                          "workflow_extra_bytes": effect(costs, seed),
                          "paired_outcomes": dict(Counter(pair["outcome"] for pair in selected))})
    return cells


def history_summary(pairs, count, seed):
    by_history = []
    for cohort in range(1, count + 1):
        matching = [pair for pair in pairs if pair["cohort"] == cohort]
        known = [pair for pair in matching if pair["observed_pair"]]
        summary = {
            "cohort": cohort, "observed_pairs": len(known),
            "by_arm": {arm: {m: sum(p["behavior"][arm][m] for p in known) for m in TIMING} for arm in ARMS},
            "paired_outcomes": dict(Counter(pair["outcome"] for pair in matching)),
        }
        for measure in TIMING:
            key = measure + "_effect"
            summary[key] = mean(pair[key] for pair in known) if known else None
        by_history.append(summary)
    estimates = {}
    for measure in TIMING:
        key = measure + "_effect"
        estimates[key] = effect([row[key] for row in by_history if row[key] is not None], seed)
    return by_history, estimates


def openness_trends(pairs, seed):
    levels = ENDPOINTS["openness"]["eligible_levels"]
    by_cohort = defaultdict(dict)
    for pair in pairs:
        if pair["world"] == "changed" and pair["openness"] in levels:
            by_cohort[pair["cohort"]][pair["openness"]] = pair
    estimands = {
        "workflow_extra_bytes": lambda pair: -pair["total_bytes_saved"] if pair["joint_exact"] else None,
        "legacy_route_effect": lambda pair: pair["legacy_publish_effect"],
    }
    trends = {}
    for name, value in estimands.items():
        common = {cohort: [value(group[level]) for level in levels] for cohort, group in by_cohort.items()
                  if all(value(group[level]) is not None for level in levels)}
        trends[name] = {
            "common_eligible_histories": sorted(common),
            "sample_by_history": [{"cohort": cohort, "effect_by_openness": dict(zip(levels, values, strict=True))}
                                  for cohort, values in common.items()],
            "levels": {n: effect([row[index] for row in common.values()], seed) for index, n in enumerate(levels)},
            "contrasts": [{"from": lower, "to": higher, **effect(
                [row[levels.index(higher)] - row[levels.index(lower)] for row in common.values()], seed
            )} for lower, higher in ENDPOINTS["openness"]["contrasts"]],
        }
    return trends


def read_steps(result, layout):
    aliases = {name for family in layout["families"].values() for name in family}
    steps = []
    for event in result["trace"]:
        step = {field: event[field] for field in ("status", "workspace", "coverage", "read_bytes")}
        action = event["action"]
        if (isinstance(action, list) and len(action) == 2 and action[0] == "read"
                and isinstance(action[1], str) and action[1] in aliases):
            step["artifact"] = action[1]
        for key in ("detail", "catalog_read_bytes", "packet_sha256"):
            if key in event:
                step[key] = event[key]
        steps.append(step)
    return steps


def witness(pair, rows, design):
    key = tuple(pair[field] for field in COORDINATES)
    layout = design["layouts"][pair["layout"]]
    result = {arm: rows[key + (arm,)]["result"] for arm in ARMS}
    proof = {
        **{field: pair[field] for field in (*COORDINATES, "layout", "outcome", "total_bytes_saved")},
        "arms": {arm: {field: outcome[field] for field in ("exact", "status", "workspace", "total_read_bytes", "decisions")}
                 | {"steps": read_steps(outcome, layout)} for arm, outcome in result.items()},
    }
    memory = result["solidified"]
    if (pair["world"] == "changed" and memory["legacy_published"] and pair["behavior"]["solidified"]["late_inspection"]):
        checked = next(event for event in memory["trace"] if event["status"] == "catalog_inspected")
        if checked["workspace"] == LEGACY:
            covered = set(checked["coverage"])
            remain = sum(part["file"]["bytes"] for part in layout["families"][LEGACY].values()
                         if not set(part["covers"]) <= covered)
            switch = layout["route_totals"][NEW]
            if switch != memory["minimum_artifact_bytes"]:
                raise ValueError("The reset target must be the graph-minimal changed route")
            proof["cost_to_go_at_catalog"] = {
                "legacy_bytes_already_paid": pair["behavior"]["solidified"]["legacy_bytes_before_catalog"],
                "finish_legacy_bytes": remain, "reset_then_snapshot_bytes": switch,
                "reset_extra_bytes_at_that_state": switch - remain,
            }
    return proof


def derive(report, audit, design):
    if report["study"] != STUDY or report["endpoints"] != ENDPOINTS or report["mode"] != "model":
        raise ValueError("The report does not belong to the qualified real replication")
    pairs, rows = paired_behaviors(report)
    seed = report["seed"] + 130
    histories, effects = history_summary(pairs, report["cohorts"], seed)
    controls = exposure_check(audit, report, design["max_turns"])
    return {
        "study": STUDY, "seed": report["seed"], "cohorts": report["cohorts"],
        "endpoints": ENDPOINTS, "first_request_control": controls, "observed_pairs": sum(p["observed_pair"] for p in pairs),
        "source_history_effects": effects, "by_history": histories,
        "exposed_workflow_episodes": sum(row["memory_exposed"] for row in rows.values() if row["arm"] == "solidified"),
        "cells": cell_summaries(pairs, rows, seed), "changed_open_trends": openness_trends(pairs, seed),
        "pair_outcomes": dict(Counter(pair["outcome"] for pair in pairs)),
        "jointly_exact_workflow_extra_bytes": -sum(pair["total_bytes_saved"] for pair in pairs if pair["joint_exact"]),
        "pairs": pairs,
    }, [witness(pair, rows, design) for pair in pairs
        if pair["outcome"] in {"saved_bytes", "spent_extra_bytes", "helped_completion", "harmed_completion"}]


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("verified_run", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    root, destination = args.verified_run, args.output
    receipt = load(root / "verification.json")
    files = (("report.json", "report_sha256"), ("decision-audit.json", "audit_sha256"),
             ("public-result.json", "public_result_sha256"))
    if receipt["status"] != "verified" or receipt["new_model_calls_for_replay"] != 0:
        raise ValueError("Supply an independently replayed original run")
    for name, field in files:
        if sha256((root / name).read_bytes()).hexdigest() != receipt[field]:
            raise ValueError("An original analysis input changed")
    report, audit = load(root / "report.json"), load(root / "decision-audit.json")
    design = load(root / "suite" / "design.json")
    if sha256((root / "suite" / "design.json").read_bytes()).hexdigest() != report["design_sha256"]:
        raise ValueError("The qualified fixture design changed")
    result, witnesses = derive(report, audit, design)
    destination.mkdir(parents=True, exist_ok=True)
    binding = {"source_public_result_sha256": receipt["public_result_sha256"],
               "original_report_sha256": receipt["report_sha256"]}
    save(destination / "replication-analysis.json", result | binding)
    save(destination / "trajectory-witnesses.json", binding | {
        "selection": "All pairs with unequal verified correctness or unequal aggregate read cost among jointly exact releases.",
        "cases": witnesses,
    })


if __name__ == "__main__":
    main()
