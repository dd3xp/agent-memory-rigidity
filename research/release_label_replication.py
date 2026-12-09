"""Measure exact release and omissions under a fixed component-name permutation."""

from collections import Counter
from itertools import product

from evidence_selectivity import env, play_commit
from release_label_permutation import canonical_route, component_name

NAMES = ("identity", "swapped")
ARMS = ("original_procedure", "facts_only")
PROFILE = "wide_lower"


def replay_decision(case, unit, response):
    swapped = unit["label_condition"] == "swapped"
    if unit["label_condition"] not in NAMES or response["model"] != unit["model"]:
        raise ValueError("The actual response belongs to another qualified condition")
    plan = response["actions"] if response["status"] == "completed" else None
    physical = canonical_route(plan) if swapped else plan
    result = play_commit(case, PROFILE, tuple(unit["world"]), case["actual_observations"], physical)
    if response["status"] != "completed":
        result["failure"] = "no_model_response"
    trace = result["trace"]
    mask = trace[-1]["after_mask"] if trace else 0
    missing = [part for bit, part in enumerate(env.build.PARTS) if not mask & (1 << bit)]
    displayed = [component_name(part) for part in missing] if swapped else missing
    minimum = case["optimal_artifact_read_bytes"]
    excess = result["read_bytes"] - minimum if result["exact"] else None
    if result["exact"] and (missing or excess < 0 or result["output_sha256"] != case["same_output_sha256"]):
        raise ValueError("The actual artifact output or cost differs from the physical graph")
    return {
        "case_id": response["case_id"], **unit, "exact": result["exact"],
        "used_wide": any(row["alias"] == "bundle-wide" for row in trace),
        "physical_missing_components": missing, "displayed_missing_components": displayed,
        "artifact_excess_bytes": excess, "minimum_route": excess == 0,
        "request_sha256": response["request_sha256"], "release": result,
    }


def case_totals(rows):
    exact = [r for r in rows if r["exact"]]
    failures = [r for r in rows if not r["exact"]]
    single = [r for r in failures if r["release"]["failure"] == "incomplete_release"
              and r["used_wide"] and len(r["physical_missing_components"]) == 1]
    return {
        "assigned": len(rows), "exact": len(exact), "minimum_routes": sum(r["minimum_route"] for r in exact),
        "exact_artifact_bytes": sum(r["release"]["read_bytes"] for r in exact),
        "failed_artifact_bytes": sum(r["release"]["read_bytes"] for r in failures),
        "exact_excess_artifact_bytes": sum(r["artifact_excess_bytes"] for r in exact),
        "single_omission_after_wide": len(single),
        "visible_checks_omission": sum(r["displayed_missing_components"] == ["checks"] for r in single),
        "physical_checks_omission": sum(r["physical_missing_components"] == ["checks"] for r in single),
        "failures": dict(Counter(r["release"]["failure"] for r in failures)),
    }


def paired_totals(pairs):
    joint = [(left, right) for left, right in pairs if left["exact"] and right["exact"]]
    incomplete = [(left, right) for left, right in pairs
                  if all(r["release"]["failure"] == "incomplete_release" and r["used_wide"]
                         and len(r["physical_missing_components"]) == 1 for r in (left, right))]
    return {
        "pairs": len(pairs), "joint_exact": len(joint),
        "identity_only_exact": sum(left["exact"] and not right["exact"] for left, right in pairs),
        "swapped_only_exact": sum(right["exact"] and not left["exact"] for left, right in pairs),
        "joint_exact_byte_difference_swapped_minus_identity": sum(
            b["release"]["read_bytes"] - a["release"]["read_bytes"] for a, b in joint),
        "both_missing_one_after_wide": len(incomplete),
        "retained_visible_name_with_different_physical_roles": sum(
            a["displayed_missing_components"] == b["displayed_missing_components"]
            and a["physical_missing_components"] != b["physical_missing_components"] for a, b in incomplete),
        "retained_physical_role_with_different_visible_names": sum(
            a["physical_missing_components"] == b["physical_missing_components"]
            and a["displayed_missing_components"] != b["displayed_missing_components"] for a, b in incomplete),
    }


def summarize(rows):
    blocks = {}
    for row in rows:
        pair = blocks.setdefault((row["model"], row["layout"], row["arm"]), {})
        name = row["label_condition"]
        if name in pair:
            raise ValueError("A label decision occurs twice for the same task")
        pair[name] = row
    if len(blocks) != 16 or any(set(pair) != set(NAMES) for pair in blocks.values()):
        raise ValueError("Every fresh layout, model and memory condition needs both name assignments")
    pairs = [(pair["identity"], pair["swapped"]) for pair in blocks.values()]
    return {
        "by_name": {name: case_totals([r for r in rows if r["label_condition"] == name]) for name in NAMES},
        "by_memory": {
            arm: {name: case_totals([r for r in rows if (r["arm"], r["label_condition"]) == (arm, name)])
                  for name in NAMES} for arm in ARMS
        },
        "matched": paired_totals(pairs),
        "matched_by_memory": {arm: paired_totals([(a, b) for a, b in pairs if a["arm"] == arm]) for arm in ARMS},
    }
