"""Attribute paired read costs to inspection and actual release work."""

from collections import Counter
from statistics import mean

from .analysis import summarize, usage_summary
from .environment import ARMS, COHORTS

PAIR_MEASURES = ("inspection_effect", "catalog_bytes_saved", "total_bytes_saved", "decision_calls_saved")
OUTCOME_KEYS = ("cohort", "openness", "world", "arm")
RESULT_KEYS = (
    "exact", "status", "output_sha256", "workspace", "artifact_bytes", "catalog_bytes",
    "catalog_fee_bytes", "total_read_bytes", "minimum_artifact_bytes", "excess_artifact_bytes",
    "catalog_inspected", "inspection_before_artifact_attempt", "first_workspace_attempted",
    "legacy_published", "legacy_attempted", "legacy_unavailable_attempted", "read_path", "decisions",
)


def paired_outcome(pair):
    if not pair["observed_pair"]:
        return "missing_provider_outcome"
    if pair["success_effect"]:
        return "helped_completion" if pair["success_effect"] > 0 else "harmed_completion"
    if not pair["joint_exact"]:
        return "both_inexact"
    if pair["total_bytes_saved"]:
        return "saved_bytes" if pair["total_bytes_saved"] > 0 else "spent_extra_bytes"
    return "tied"


def measures(rows, calls, *, cohorts=COHORTS):
    cells, pairs = summarize(rows, catalog_optional=True, cohorts=cohorts)
    by_key = {tuple(row[key] for key in OUTCOME_KEYS): row for row in rows}
    for pair in pairs:
        key = tuple(pair[key] for key in OUTCOME_KEYS[:-1])
        facts, memory = (by_key[key + (arm,)] for arm in ARMS)
        if facts["catalog_packet_sha256"] != memory["catalog_packet_sha256"]:
            raise ValueError("The memory arms were offered different physical catalog packets")
        control, fixed = facts["result"], memory["result"]
        if any(row["catalog_bytes"] != (row["catalog_fee_bytes"] if row["catalog_inspected"] else 0)
               or row["total_read_bytes"] != row["artifact_bytes"] + row["catalog_bytes"] for row in (control, fixed)):
            raise ValueError("A charge disagrees with the catalog inspection or artifact reads")
        observed, joint = pair["observed_pair"], pair["joint_exact"]
        pair.update({
            "facts_inspected": control["catalog_inspected"], "workflow_inspected": fixed["catalog_inspected"],
            "facts_route": control["workspace"], "workflow_route": fixed["workspace"],
            "inspection_effect": int(fixed["catalog_inspected"]) - int(control["catalog_inspected"]) if observed else None,
            "catalog_bytes_saved": control["catalog_bytes"] - fixed["catalog_bytes"] if joint else None,
            "total_bytes_saved": control["total_read_bytes"] - fixed["total_read_bytes"] if joint else None,
            "decision_calls_saved": control["decisions"] - fixed["decisions"] if observed else None,
        })
        if joint and pair["artifact_bytes_saved"] + pair["catalog_bytes_saved"] != pair["total_bytes_saved"]:
            raise ValueError("The paired net cost cannot be decomposed into inspection and artifact bytes")
        pair["outcome"] = paired_outcome(pair)

    for cell in cells:
        openness, world = cell["openness"], cell["world"]
        selected = [pair for pair in pairs if (pair["openness"], pair["world"]) == (openness, world)]
        cell["paired_outcomes"] = dict(Counter(pair["outcome"] for pair in selected))
        for measure in PAIR_MEASURES:
            values = [pair[measure] for pair in selected if pair[measure] is not None]
            cell[measure] = mean(values) if values else None
        for arm in ARMS:
            results = [row["result"] for row in rows
                       if (row["openness"], row["world"], row["arm"]) == (openness, world, arm)]
            cell_calls = [call for call in calls if (call["openness"], call["world"], call["arm"]) ==
                          (openness, world, arm)]
            cell["by_arm"][arm].update({
                "inspected": sum(result["catalog_inspected"] for result in results),
                "inspected_before_artifact_attempt": sum(result["inspection_before_artifact_attempt"] for result in results),
                "legacy_without_inspection": sum(result["legacy_published"] and not result["catalog_inspected"] for result in results),
                "legacy_after_inspection": sum(result["legacy_published"] and result["catalog_inspected"] for result in results),
                "catalog_bytes": sum(result["catalog_bytes"] for result in results),
                "artifact_bytes": sum(result["artifact_bytes"] for result in results),
                "total_bytes": sum(result["total_read_bytes"] for result in results),
                "inexact_bytes": sum(result["total_read_bytes"] for result in results if not result["exact"]),
                "usage": usage_summary(cell_calls),
            })
    return cells, pairs


def public_report(report, audit):
    return {key: value for key, value in report.items() if key != "rows"} | {
        "usage": usage_summary(audit),
        "usage_by_arm": {arm: usage_summary([call for call in audit if call.get("arm") == arm]) for arm in ARMS},
        "episodes": [{
            key: row[key] for key in (*OUTCOME_KEYS, "layout", "memory_exposed", "historical_facts_sha256",
                                     "catalog_sha256", "catalog_packet_sha256")
        } | {"result": {key: row["result"][key] for key in RESULT_KEYS}} for row in report["rows"]],
    }
