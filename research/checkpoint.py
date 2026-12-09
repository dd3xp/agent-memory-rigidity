"""Record verified experiment summaries while keeping the raw evidence in .runs."""

from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import json
import re

from build_reuse import PARTS

PROJECT = Path(__file__).resolve().parent.parent
ARCHIVE = PROJECT / ".runs"
STATE = ARCHIVE / "research-work-state.json"
ARTIFACT_READS = {
    "bundle-left", "bundle-right", "bundle-wide", "bundle-snapshot", *(f"compile-{part}" for part in PARTS),
}
SECONDARY_EVIDENCE = ("summary", "continuation_format_audit", "execution_audit",
                      "guarantee_handoff_diagnostic", "acquisition_order_analysis", "value_matched_analysis", "selectivity_summary", "cost_table_summary", "authored_prior_summary", "cost_counterpart_summary", "scope_indicator_summary", "feedback_revision_summary",
                      "fee_transfer_summary", "fee_transfer_transport_summary", "paired_input_contract", "model_free_proof",
                      "fee_followthrough_summary", "fee_followthrough_conditional_proof",
                      "equal_evidence_route_summary", "equal_evidence_coverage_summary",
                      "equal_evidence_facts_summary", "coverage_feedback_summary", "release_label_permutation_summary",
                      "label_replication_summary", "coverage_preview_summary", "coverage_memory_transfer_summary")
PAIRED_METRICS = (
    "paired_on_jointly_exact_layouts",
    "paired_first",
    "paired_procedure_vs_facts",
    "paired_scope_effect",
    "paired_revision_effect",
    "paired_handoff_effect",
    "paired_bundle_effect",
    "paired_overhead_switches",
    "paired_evidence_order_effect",
    "paired_price_order",
    "conditional_second_decisions",
    "paired_value_effect",
    "value_matched_totals",
    "value_memory_interaction",
    "favorable_evidence_use",
    "paired_selectivity_effect",
    "selectivity_totals",
    "paired_cost_table_effect",
    "cost_table_totals",
    "paired_authored_prior_effect",
    "authored_prior_totals",
    "paired_authored_cost_interaction",
    "authored_cost_counterpart_totals",
    "paired_scope_indicator_effect",
    "scope_indicator_totals",
    "paired_feedback_revision_effect",
    "feedback_revision_trajectories",
    "feedback_revision_totals",
    "paired_fee_transfer_effect",
    "fee_transfer_totals",
    "fee_transfer_trajectories",
    "fee_transfer_transport",
    "fee_followthrough_totals",
    "paired_fee_followthrough",
    "fee_followthrough_transport",
    "paired_equal_evidence_routes",
    "equal_evidence_route_totals",
    "equal_evidence_route_transport",
    "paired_equal_evidence_facts_control",
    "equal_evidence_facts_control_totals",
    "equal_evidence_facts_transport",
    "coverage_feedback_totals",
    "paired_coverage_feedback",
    "coverage_feedback_transport",
    "release_label_permutation_totals",
    "release_label_permutation_transport",
    "label_replication_totals",
    "label_replication_transport",
    "label_replication_pairs",
    "coverage_preview_totals",
    "coverage_preview_pairs",
    "coverage_preview_transport",
    "coverage_memory_transfer_totals",
    "coverage_memory_transfer_pairs",
    "coverage_memory_transfer_transport",
    "coverage_price_reversal_totals",
    "coverage_price_reversal_pairs",
    "coverage_price_reversal_transport",
    "gpt6_open_route_totals",
    "gpt6_open_route_pairs",
    "gpt6_open_route_transport",
    "workflow_upgrade_totals",
    "workflow_upgrade_pairs",
    "workflow_upgrade_transport",
    "workflow_upgrade_author_notes",
)
COUNTS = ("assigned", "exact", "first_assigned", "first_valid", "followup_assigned",
          "followup_exact", "training_exact", "held_out_count", "held_out_exact", "exact_training",
          "update_exact", "mixed_count", "mixed_exact", "legacy_count", "legacy_exact",
          "skipped_catalog_decisions", "blind_adoption_attempts_after_skip", "stale_rejections_after_skip", "paired_cases",
          "reused_original_model_decisions", "normalized_original_replies", "new_continuation_decisions", "normalizations", "first_optimal", "authored_notes", "historical_source_cases", "revision_accepted",
          "distinct_revision", "verified_feedback_cases", "writer_draft_words", "revision_word_limit", "incomplete_release_count")


def read(path):
    return json.loads(path.read_bytes())


def evidence(path, expected):
    file = Path(path).resolve()
    if ARCHIVE.resolve() not in file.parents:
        raise ValueError(f"Experiment evidence must stay under {ARCHIVE}")
    if sha256(file.read_bytes()).hexdigest() != expected:
        raise ValueError(f"The archived bytes differ for {file.name}")
    return {"file": file.relative_to(PROJECT).as_posix(), "sha256": expected}


def numbers(value):
    """Project paired data and cell totals without copying any model text."""
    if isinstance(value, dict):
        result = {key: numbers(item) for key, item in value.items()
                  if isinstance(key, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,96}", key)
                  and (item is None or isinstance(item, (dict, list, bool, int, float)))}
        layout = value.get("layout")
        if isinstance(layout, str) and re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", layout):
            result["layout"] = layout
        if "artifact_read_path" in value:
            path = value["artifact_read_path"]
            if not isinstance(path, list) or any(not isinstance(alias, str) or alias not in ARTIFACT_READS
                                                 for alias in path):
                raise ValueError("The release path contains an unknown artifact action")
            result["artifact_read_path"] = path
        return result
    if isinstance(value, list):
        return [numbers(item) for item in value
                if item is None or isinstance(item, (dict, list, bool, int, float))]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    raise ValueError("A numeric result contains an unsupported value")


def snapshot(study_ids):
    entries = read(STATE)["series_since_automation_correction"]
    studies = []
    for study_id in study_ids:
        record = entries[study_id]
        report = evidence(record["report"], record["report_sha256"])
        data = read(PROJECT / report["file"])
        verification = read((PROJECT / report["file"]).with_name("verification.json"))
        if verification["sha256"] != report["sha256"]:
            raise ValueError(f"The original report has no matching verification for {study_id}")
        actual = data.get("actual_physical_requests", data.get("physical_requests"))
        if type(actual) is not int or actual != record["actual_model_requests"]:
            raise ValueError(f"Physical request accounting does not agree for {study_id}")
        artifacts = {
            key: evidence(record[key], record[key + "_sha256"])
            for key in SECONDARY_EVIDENCE if key in record
        }
        parent = (PROJECT / report["file"]).parent
        sources = {file.name: sha256(file.read_bytes()).hexdigest()
                   for file in sorted(parent.glob("*.py"))}
        studies.append({
            "id": study_id,
            "physical_model_requests": actual,
            "report": report,
            "additional_evidence": artifacts,
            "source_sha256": sources,
            "plan_sha256": data.get("plan_sha256", data.get("design_sha256")),
            "counts": {key: record[key] for key in COUNTS if type(record.get(key)) is int},
            "cells": numbers(record.get("cells")),
            "paired_metrics": {key: numbers(record[key]) for key in PAIRED_METRICS if key in record},
        })
    return {"schema_version": 1,
            "total_physical_model_requests": sum(row["physical_model_requests"] for row in studies),
            "studies": studies}


def main():
    parser = ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="command", required=True)
    capture = subcommands.add_parser("capture", help="Write a new summary from verified local runs.")
    capture.add_argument("output", type=Path)
    capture.add_argument("studies", nargs="+")
    verify = subcommands.add_parser("verify", help="Rederive the snapshot from its referenced local runs.")
    verify.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    if args.command == "capture":
        study_ids = args.studies
        if len(set(study_ids)) != len(study_ids):
            parser.error("Each study can be included only once.")
        result = snapshot(study_ids)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8", newline="\n") as file:
            json.dump(result, file, indent=2, sort_keys=True, ensure_ascii=True, allow_nan=False)
            file.write("\n")
    else:
        stored = read(args.snapshot)
        result = snapshot(row["id"] for row in stored["studies"])
        if result != stored:
            raise ValueError("The committed summary differs from its verified local evidence")
    print(json.dumps({"verified_studies": len(result["studies"]),
                      "actual_model_requests": result["total_physical_model_requests"],
                      "model_calls_for_this_check": 0}))


if __name__ == "__main__":
    main()