"""Pair decisions by history and recompute the observable costs from release receipts."""

from argparse import ArgumentParser
from collections import Counter
from csv import DictWriter
from hashlib import sha256
from itertools import product
from pathlib import Path
from statistics import mean

from .catalog_study import episode_key
from .commitment_cost import catalog_state
from .environment import ARMS, LEGACY, MAX_TURNS, NEW, OPENNESS, WORLD_STATES
from .remaining_cost import COHORTS, CONTROLLED, DISPLAYS, ENDPOINTS, LOW_FIRST, NATURAL, SEED, STUDY
from .replication_analysis import (
    behavior, cell_summaries, effect, exposure_check, history_summary, openness_trends, paired_behaviors, read_steps,
)
from .runner import load, save


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def export_csv(path, rows):
    with path.open("x", newline="", encoding="utf-8") as stream:
        writer = DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def observed(result):
    return not result["status"].startswith("provider_")


def natural_records(report, design, plan):
    cases = {episode_key(case): case for case in design["evaluation"]}
    records = []
    for row in report["rows"]:
        item = row["result"]
        key = episode_key(row)
        state = catalog_state(item, design["layouts"][row["layout"]],
                              cases[key] | {"reference": plan["references"][key]})
        timing = behavior(row)
        if timing["legacy_bytes_before_catalog"] != state["legacy_bytes_before_catalog"]:
            raise ValueError("The two pre-inspection ledgers differ")
        at = state["at_inspection"]
        gap = at["remaining_gap_keep_minus_restart"] if at else None
        records.append({
            **{field: row[field] for field in ("cohort", "layout", "world", "openness", "arm", "memory_exposed")},
            **{field: item[field] for field in ("status", "exact", "workspace", "decisions", "artifact_bytes",
                                               "catalog_bytes", "total_read_bytes", "excess_artifact_bytes")},
            **timing, "first_paid_old_pack_before_catalog": state["first_paid_old_pack_before_catalog"],
            "workspace_at_inspection": at["workspace"] if at else None,
            "remaining_gap_keep_minus_restart": gap, "reset_after_catalog": at["did_reset_after_catalog"] if at else None,
        })
    return records


def summarize_natural(records):
    rows = []
    for arm in ARMS:
        assigned = [r for r in records if r["arm"] == arm]
        data = [r for r in assigned if observed(r)]
        eligible = [r for r in data if r["world"] == "changed" and r["openness"] > 1]
        paid = [r for r in data if r["precommitment"]]
        rows.append({
            "arm": arm, "assigned": len(assigned), "observed": len(data),
            "exact": sum(r["exact"] for r in data), "paid_before_or_without_query": len(paid),
            "histories_with_early_payment": sorted({r["cohort"] for r in paid}),
            "actually_inspected_late": sum(r["late_inspection"] for r in paid),
            "paid_without_inspection": sum(not r["catalog_inspected"] for r in paid),
            "inspected": sum(r["catalog_inspected"] for r in data),
            "changed_open_observed": len(eligible),
            "changed_open_exact": sum(r["exact"] for r in eligible),
            "changed_open_legacy": sum(r["workspace"] == LEGACY for r in eligible),
            "legacy_despite_positive_saving_after_query": sum(
                r["workspace"] == LEGACY and (r["remaining_gap_keep_minus_restart"] or 0) > 0 for r in eligible),
            "total_artifact_bytes_assigned": sum(r["artifact_bytes"] for r in assigned),
            "total_catalog_bytes_assigned": sum(r["catalog_bytes"] for r in assigned),
            "inexact_charges_retained": sum(r["total_read_bytes"] for r in assigned if not r["exact"]),
        })
    return rows


def matched_worlds(pairs):
    values = {(p["cohort"], p["world"], p["openness"]): -p["total_bytes_saved"]
              for p in pairs if p["joint_exact"]}
    levels = OPENNESS[1:]
    samples = []
    for cohort in range(1, COHORTS + 1):
        if all((cohort, world, level) in values for world, level in product(WORLD_STATES, levels)):
            samples.append({"cohort": cohort, **{
                world: [values[cohort, world, level] for level in levels] for world in WORLD_STATES}})
    differences = [[r["changed"][i] - r["stable"][i] for i in range(len(levels))] for r in samples]
    return {"levels": list(levels), "common_samples": samples,
            "changed_minus_stable": [effect([row[i] for row in differences], SEED) for i in range(len(levels))],
            "interaction_2_to_8": effect([row[-1] - row[0] for row in differences], SEED)}


def controlled_records(rows):
    matched = {}
    records = []
    for row in rows:
        cohort, arm, display = (row[key] for key in ("cohort", "arm", "display"))
        key = cohort, arm, display
        result = row["result"]
        trail = result["trace"]
        totals = row["remaining_reference"]
        if (key in matched or (row["world"], row["openness"]) != ("changed", 8)
                or [step["status"] for step in trail[:2]] != ["read", "catalog_inspected"]
                or trail[0]["workspace"] != LEGACY or trail[0]["read_bytes"] != LOW_FIRST
                or trail[1]["catalog_read_bytes"] != 768 or len(totals) != 8
                or totals[LEGACY] - totals[NEW] != 776 or totals[NEW] != min(totals.values())):
            raise ValueError("The controlled decision state or assignment differs")
        paid = sum(step["read_bytes"] for step in trail[2:])
        excess = paid - totals[NEW] if result["exact"] else None
        if (paid != row["remaining_actual"] or excess != row["remaining_excess"]
                or paid + LOW_FIRST + 768 != result["total_read_bytes"] or (excess is not None and excess < 0)):
            raise ValueError("The continuation cost cannot be reconstructed")
        record = {
            "cohort": cohort, "arm": arm, "display": display, "memory_exposed": row["memory_exposed"],
            "status": result["status"], "exact": result["exact"], "published_route": result["workspace"],
            "snapshot": result["workspace"] == NEW if observed(result) else None,
            "reset": row["reset"], "remaining_legacy": totals[LEGACY], "remaining_snapshot": totals[NEW],
            "remaining_paid": paid, "remaining_excess": excess, "total_bytes": result["total_read_bytes"],
        }
        matched[key] = (row, record)
        records.append(record)
    if set(matched) != set(product(range(1, COHORTS + 1), ARMS, DISPLAYS)):
        raise ValueError("Missing or unexpected continuation")
    history_rows = []
    for cohort in range(1, COHORTS + 1):
        group = [matched[cohort, arm, display][0] for arm, display in product(ARMS, DISPLAYS)]
        if any(any(c[field] != group[0][field] for c in group)
               for field in ("historical_facts_sha256", "layout", "catalog_sha256", "remaining_reference")):
            raise ValueError("Continuation arms do not have the same available evidence")
        sample = {"cohort": cohort}
        for arm in ARMS:
            (raw, a), (aided, b) = (matched[cohort, arm, name] for name in DISPLAYS)
            if raw["normalized_request_sha256"] != aided["normalized_request_sha256"]:
                raise ValueError("Disclosures changed another part of the original input")
            sample[f"{arm}_switch_effect"] = (int(b["snapshot"]) - int(a["snapshot"])
                                               if observed(a) and observed(b) else None)
            sample[f"{arm}_bytes_effect"] = (b["remaining_paid"] - a["remaining_paid"]
                                              if a["exact"] and b["exact"] else None)
        for display in DISPLAYS:
            a, b = (matched[cohort, arm, display][1] for arm in ARMS)
            sample[f"{display}_memory_switch_effect"] = (int(b["snapshot"]) - int(a["snapshot"])
                                                          if observed(a) and observed(b) else None)
        a, b = (sample[f"{arm}_switch_effect"] for arm in ARMS)
        sample["interaction"] = b - a if a is not None and b is not None else None
        history_rows.append(sample)
    effects = {key: effect([sample[key] for sample in history_rows if sample[key] is not None], SEED + 31)
               for key in history_rows[0] if key != "cohort"}
    cells = []
    for arm, display in product(ARMS, DISPLAYS):
        selected = [r for r in records if r["arm"] == arm and r["display"] == display]
        success = [r for r in selected if r["exact"]]
        cells.append({
            "arm": arm, "display": display, "assigned": len(selected), "observed": sum(map(observed, selected)),
            "exact": len(success), "switched_to_snapshot": sum(r["snapshot"] for r in success),
            "legacy": sum(r["published_route"] == LEGACY for r in success),
            "mean_excess_if_exact": mean(r["remaining_excess"] for r in success) if success else None,
            "outcomes": dict(Counter(r["status"] for r in selected)),
        })
    return records, {"by_history": history_rows, "paired_effects": effects, "cells": cells}


def derive(report, audit, design, plan):
    if (report["study"], report["endpoints"], report["mode"]) != (STUDY, ENDPOINTS, "model"):
        raise ValueError("Use a receipt-verified run of this study")
    exposure = exposure_check(audit, report, MAX_TURNS)
    if exposure["initial_requests"] != NATURAL or len(report["controlled"]) != CONTROLLED:
        raise ValueError("Unexpected natural or continuation denominator")
    natural = natural_records(report, design, plan)
    pairs, rows = paired_behaviors(report)
    if len(rows) != NATURAL or len(pairs) * 2 != NATURAL:
        raise ValueError("The original natural grid is incomplete")
    histories, estimates = history_summary(pairs, COHORTS, SEED)
    control_rows, controls = controlled_records(report["controlled"])
    cells = cell_summaries(pairs, rows, SEED)
    for cell in cells:
        for arm in ARMS:
            included = [r for r in natural if r["arm"] == arm and r["openness"] == cell["openness"]
                        and r["world"] == cell["world"] and observed(r)]
            cell["arms"][arm]["observed"] = len(included)
            for field in ("precommitment", "late_inspection", "catalog_inspected", "inspection_before_artifact_attempt"):
                cell["arms"][arm][field] = sum(r[field] for r in included)
    analysis = {
        "study": STUDY, "endpoints": ENDPOINTS, "natural_exposure": exposure,
        "descriptive_intervals": "20,000 percentile draws of complete source histories within each contrast.",
        "natural": {"by_arm": summarize_natural(natural), "cells": cells, "timing_effects": estimates,
                    "history_samples": histories, "changed_open_trends": openness_trends(pairs, SEED),
                    "matched_worlds": matched_worlds(pairs), "outcomes": dict(Counter(p["outcome"] for p in pairs)),
                    "observed_pairs": sum(p["observed_pair"] for p in pairs),
                    "joint_exact": sum(p["joint_exact"] for p in pairs),
                    "paired_charge_difference": {field: -sum(p[field + "_bytes_saved"] for p in pairs if p["joint_exact"])
                                                 for field in ("total", "catalog", "artifact")}},
        "controlled": controls,
    }
    return analysis, natural, control_rows


def export(root, destination):
    receipt = load(root / "verification.json")
    if receipt["status"] != "verified" or receipt["new_model_calls_for_replay"] != 0:
        raise ValueError("Original receipts have not been reconstructed")
    for file, field in (("report.json", "report_sha256"), ("decision-audit.json", "audit_sha256"),
                        ("public-result.json", "public_result_sha256")):
        if digest(root / file) != receipt[field]:
            raise ValueError("An input changed since offline verification")
    report, audit = load(root / "report.json"), load(root / "decision-audit.json")
    design, plan = (load(root / "suite" / name) for name in ("design.json", "remaining-plan.json"))
    if (digest(root / "suite" / "remaining-plan.json") != report["remaining_plan_sha256"]
            or digest(root / "suite" / "design.json") != report["design_sha256"]):
        raise ValueError("Fixture provenance differs from the reported run")
    analysis, natural, controlled = derive(report, audit, design, plan)
    traces = []
    for phase in ("rows", "controlled"):
        for row in report[phase]:
            labels = {k: row[k] for k in ("cohort", "openness", "world", "arm", "display") if k in row}
            steps = read_steps(row["result"], design["layouts"][row["layout"]])
            traces.append(labels | {"phase": "natural" if phase == "rows" else "controlled",
                                    "steps": steps, "terminal": row["result"]["status"]})
    destination.mkdir(exist_ok=False, parents=True)
    provenance = {"source_public_result_sha256": receipt["public_result_sha256"]}
    export_csv(destination / "natural-episodes.csv", natural)
    export_csv(destination / "natural-pairs.csv", report["paired"])
    export_csv(destination / "controlled-episodes.csv", controlled)
    export_csv(destination / "controlled-pairs.csv", analysis["controlled"]["by_history"])
    save(destination / "trajectory-witnesses.json", provenance | {"cases": traces})
    save(destination / "remaining-analysis.json", analysis | provenance)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("verified_run", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    export(args.verified_run.resolve(), args.destination.resolve())


if __name__ == "__main__":
    main()
