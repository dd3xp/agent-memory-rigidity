"""Analyze the verified price intervention without additional model calls."""

from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path
from statistics import mean

from .commitment_cost import ENDPOINTS, PRICES, SOURCE_COHORTS, STUDY
from .environment import ARMS, LEGACY, NEW, OPENNESS, WORLD_STATES
from .replication_analysis import read_steps
from .runner import load, save

COORDINATES = ("phase", "cohort", "world", "openness", "price", "arm")


def observed(row):
    return not row["result"]["status"].startswith("provider_")


def marginal(pair, better, baseline):
    left, right = (pair[name]["result"] for name in (better, baseline))
    observed_pair = all(observed(row) for row in pair.values())
    exact_pair = observed_pair and left["exact"] and right["exact"]

    def delta(key):
        return int(left[key]) - int(right[key]) if observed_pair else None

    left_state, right_state = left["at_inspection"], right["at_inspection"]
    after_old = all(state and state["workspace"] == LEGACY for state in (left_state, right_state))
    return {
        "observed_pair": observed_pair, "jointly_exact": exact_pair,
        "inspection_effect": delta("catalog_inspected"),
        "early_paid_old_effect": delta("first_paid_old_pack_before_catalog"),
        "exact_effect": delta("exact"),
        "legacy_publish_effect": delta("legacy_published"),
        "new_publish_effect": int(left["workspace"] == NEW) - int(right["workspace"] == NEW) if observed_pair else None,
        "total_bytes_effect": left["total_read_bytes"] - right["total_read_bytes"] if exact_pair else None,
        "artifact_bytes_effect": left["artifact_bytes"] - right["artifact_bytes"] if exact_pair else None,
        "catalog_bytes_effect": left["catalog_bytes"] - right["catalog_bytes"] if exact_pair else None,
        "both_inspected_while_staged_old": after_old,
        "reset_effect_after_observed_old": (int(left_state["did_reset_after_catalog"])
                                           - int(right_state["did_reset_after_catalog"])
                                           if after_old and observed_pair else None),
    }


def grids(rows):
    index = {tuple(row[key] for key in COORDINATES): row for row in rows}
    if len(index) != len(rows):
        raise ValueError("A scientific task assignment was reused")
    conditions = sorted({tuple(row[key] for key in COORDINATES[:-2]) for row in rows})
    memory, pricing = [], []
    for key in conditions:
        labels = dict(zip(COORDINATES[:-2], key, strict=True))
        for price in PRICES:
            pair = {arm: index[key + (price, arm)] for arm in ARMS}
            memory.append(labels | {"price": price} | marginal(pair, "solidified", "facts"))
        for arm in ARMS:
            pair = {price: index[key + (price, arm)] for price in PRICES}
            pricing.append(labels | {"arm": arm} | marginal(pair, "low_upfront", "original"))
    return memory, pricing


def mean_or_none(values):
    return mean(values) if values else None


def effect_summary(rows):
    keys = ("inspection_effect", "early_paid_old_effect", "exact_effect", "legacy_publish_effect",
            "new_publish_effect", "total_bytes_effect", "artifact_bytes_effect", "catalog_bytes_effect",
            "reset_effect_after_observed_old")
    return {
        "assigned_pairs": len(rows), "observed_pairs": sum(row["observed_pair"] for row in rows),
        "jointly_exact_pairs": sum(row["jointly_exact"] for row in rows),
        "both_inspected_while_staged_old": sum(row["both_inspected_while_staged_old"] for row in rows),
        **{key: mean_or_none([row[key] for row in rows if row[key] is not None]) for key in keys},
    }


def paired_cells(rows, pivot):
    conditions = sorted({(row["phase"], row["world"], row["openness"], row[pivot]) for row in rows})
    return [{"phase": phase, "world": world, "openness": openness, pivot: arm} | effect_summary([
        row for row in rows if (row["phase"], row["world"], row["openness"], row[pivot]) ==
        (phase, world, openness, arm)
    ]) for phase, world, openness, arm in conditions]


def common_contrasts(memory, key="total_bytes_effect"):
    index = {(row["price"], row["cohort"], row["world"], row["openness"]): row[key]
             for row in memory if row["phase"] == "principal"}
    result = {}
    for price in PRICES:
        eligible = [c for c in SOURCE_COHORTS
                    if all(index[price, c, world, n] is not None for world, n in product(WORLD_STATES, (2, 4, 8)))]
        samples = [{"cohort": c, "stable": [index[price, c, "stable", n] for n in (2, 4, 8)],
                    "changed": [index[price, c, "changed", n] for n in (2, 4, 8)]} for c in eligible]
        result[price] = {
            "common_cohorts": eligible, "levels": [2, 4, 8], "samples": samples,
            "changed_2_to_4": mean_or_none([row["changed"][1] - row["changed"][0] for row in samples]),
            "changed_4_to_8": mean_or_none([row["changed"][2] - row["changed"][1] for row in samples]),
            "changed_2_to_8": mean_or_none([row["changed"][2] - row["changed"][0] for row in samples]),
            "changed_minus_stable_by_level": [
                mean_or_none([row["changed"][i] - row["stable"][i] for row in samples]) for i in range(3)
            ],
        }
    return result


def summary_by_condition(rows):
    cells = []
    groups = sorted({tuple(row[key] for key in ("phase", "world", "openness", "price", "arm")) for row in rows})
    for group in groups:
        labels = dict(zip(("phase", "world", "openness", "price", "arm"), group, strict=True))
        subset = [row for row in rows if all(row[key] == value for key, value in labels.items())]
        results = [row["result"] for row in subset]
        cells.append(labels | {
            "assigned": len(subset), "observed": sum(observed(row) for row in subset),
            "exact": sum(result["exact"] for result in results),
            "inspected": sum(result["catalog_inspected"] for result in results),
            "early_old_pack": sum(result["first_paid_old_pack_before_catalog"] for result in results),
            "late_catalog_after_old_pack": sum(result["first_paid_old_pack_before_catalog"] and result["catalog_inspected"]
                                               for result in results),
            "total_artifact_bytes": sum(result["artifact_bytes"] for result in results),
            "total_catalog_bytes": sum(result["catalog_bytes"] for result in results),
            "bytes_on_inexact_trials": sum(result["total_read_bytes"] for result in results if not result["exact"]),
            "published_route_counts": dict(Counter(result["workspace"] for result in results if result["exact"])),
        })
    return cells


def controlled_optimum(conditional):
    result = []
    for price in PRICES:
        rows = [row for row in conditional if row["price"] == price]
        cases = []
        for row in rows:
            raw = row["result"]
            state = raw["at_inspection"]
            if not state or state["workspace"] != LEGACY or not raw["first_paid_old_pack_before_catalog"]:
                raise ValueError("Conditional trial did not preserve the controlled starting state")
            remaining_bytes = raw["artifact_bytes"] - raw["legacy_bytes_before_catalog"]
            keep, restart = state["finish_workspace_bytes"], state["cheapest_restart_bytes"]
            best = min(keep, restart)
            if raw["exact"] and remaining_bytes < best:
                raise ValueError("A continuation beat the physical graph reference")
            cases.append({
                "cohort": row["cohort"], "arm": row["arm"], "published_workspace": raw["workspace"],
                "exact": raw["exact"], "observed": observed(row), "reset": state["did_reset_after_catalog"],
                "finish_old_more_bytes": keep, "switch_to_snapshot_more_bytes": restart,
                "remaining_gap_keep_minus_restart": keep - restart, "actual_remaining_artifact_bytes": remaining_bytes,
                "remaining_excess_if_exact": remaining_bytes - best if raw["exact"] else None,
                "total_read_bytes": raw["total_read_bytes"], "initial_old_pack_bytes": raw["legacy_bytes_before_catalog"],
            })
        result.append({
            "price": price, "assigned": len(cases), "observed": sum(case["observed"] for case in cases),
            "exact": sum(case["exact"] for case in cases),
            "new_route": sum(case["published_workspace"] == NEW for case in cases),
            "old_route": sum(case["published_workspace"] == LEGACY for case in cases),
            "graph_minimum": sum(case["remaining_excess_if_exact"] == 0 for case in cases),
            "resets": sum(case["reset"] for case in cases),
            "cases": cases,
        })
    return result


def witness_rows(report, plan):
    witnesses = []
    for row in report["rows"]:
        result = row["result"]
        salient = (row["phase"] == "conditional" or not result["exact"] or
                   result["first_paid_old_pack_before_catalog"] or result["excess_artifact_bytes"] != 0)
        if salient:
            layout = plan["layouts"][row["layout"]][row["price"]]
            witnesses.append({key: row[key] for key in (*COORDINATES, "layout")} | {
                "exact": result["exact"], "status": result["status"], "route": result["workspace"],
                "total_read_bytes": result["total_read_bytes"], "graph_reference": row["reference"],
                "at_inspection": result["at_inspection"], "steps": read_steps(result, layout),
            })
    return witnesses


def derive(report, plan):
    if (report["study"], report["mode"], report["endpoints"]) != (STUDY, "model", ENDPOINTS):
        raise ValueError("Only a real receipt-verified commitment study may be published")
    memory, price = grids(report["rows"])
    return {
        "study": STUDY, "principal_tasks": report["principal_tasks"], "conditional_tasks": report["conditional_tasks"],
        "catalog_fee_bytes": report["catalog_fee_bytes"], "cohorts": report["cohorts"],
        "paired_early_source_cohorts": report["paired_early_source_cohorts"],
        "cells": summary_by_condition(report["rows"]),
        "memory_pairs": memory, "price_pairs": price,
        "memory_cells": paired_cells(memory, "price"), "price_cells": paired_cells(price, "arm"),
        "same_history_open_cost_contrasts": common_contrasts(memory),
        "conditional": controlled_optimum([r for r in report["rows"] if r["phase"] == "conditional"]),
    }, witness_rows(report, plan)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("verified_run", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    root = args.verified_run
    receipt = load(root / "verification.json")
    if receipt["status"] != "verified" or receipt["new_model_calls_for_replay"] != 0:
        raise ValueError("The original driver and original receipt replay must verify first")
    report_path = root / "report.json"
    result = root / "public-result.json"
    plan_path = root / "suite/commitment-plan.json"
    sha = lambda path: sha256(path.read_bytes()).hexdigest()
    report, plan = load(report_path), load(plan_path)
    if (sha(report_path), sha(result), sha(plan_path)) != (
            receipt["report_sha256"], receipt["public_result_sha256"], report["commitment_plan_sha256"]):
        raise ValueError("An approved analysis input changed")
    analysis, traces = derive(report, plan)
    args.output.mkdir(parents=True, exist_ok=False)
    binding = {"original_report_sha256": receipt["report_sha256"],
               "source_public_result_sha256": receipt["public_result_sha256"]}
    save(args.output / "commitment-analysis.json", binding | analysis)
    save(args.output / "trajectory-witnesses.json", binding | {
        "selection": "All conditional trajectories plus principal inexact, early legacy-pack, or excess-cost trajectories.",
        "cases": traces,
    })


if __name__ == "__main__":
    main()
