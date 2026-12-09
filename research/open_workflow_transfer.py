"""Replay how GPT-6 uses a GPT-5.6 workflow in open build routes."""

from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from statistics import median
import json

from equal_evidence_routes import GAP, PRICE_ARMS, WORLD, build, env, graph, price_cases
from release_label_replication import case_totals

ARMS = ("facts_only", "old_workflow")
LAYOUT_INDICES = tuple(range(1200, 1212))
READ_ALIASES = {"bundle-left", "bundle-right", "bundle-wide", *(f"compile-{part}" for part in build.PARTS)}


def layouts(root):
    build.ROOT = root
    cases = dict(price_cases(index) for index in LAYOUT_INDICES)
    outputs = {profiles[PRICE_ARMS[0]]["same_output_sha256"] for profiles in cases.values()}
    if len(outputs) != len(LAYOUT_INDICES):
        raise ValueError("All held-out builds must have distinct release bytes")
    return cases


def replay(case, pricing, unit, reply):
    if (reply["model"], reply["case_id"], reply["pricing"], reply["arm"]) != (
            unit["model"], unit["case_id"], pricing, unit["arm"]):
        raise ValueError("The actual reply is outside its matched task")
    completed = reply["status"] == "completed"
    plan = reply["actions"] if completed else None
    observations = case["actual_observations"]
    release = graph.play_commit(case, pricing, WORLD, observations, plan)
    if not completed:
        release["failure"] = "no_model_response"
    trace = release["trace"]
    path = [step["alias"] for step in trace]
    covered = trace[-1]["after_mask"] if trace else 0
    missing = [part for bit, part in enumerate(build.PARTS) if not covered & (1 << bit)]
    optimum = case["optimal_artifact_read_bytes"]
    excess = release["read_bytes"] - optimum if release["exact"] else None
    if release["exact"] and (excess < 0 or release["commit_excess_expected_bytes"] != excess
                             or release["output_sha256"] != case["same_output_sha256"] or missing):
        raise ValueError("The resulting release must match the physical optimum and artifact witness")
    if not set(path) <= READ_ALIASES:
        raise ValueError("The observed action is outside the frozen artifact catalog")
    repeated = isinstance(plan, list) and len(plan) == 1 and any(
        plan[0] == ["inspect", event["sensor"]] for event in observations)
    return {
        **unit, "request_sha256": reply["request_sha256"], "provider_status": reply["status"],
        "exact": release["exact"], "minimum_route": excess == 0, "artifact_excess_bytes": excess,
        "artifact_read_path": path, "used_wide": "bundle-wide" in path, "repeated_observed_inspection": repeated,
        "physical_missing_components": missing, "displayed_missing_components": missing,
        "graph_minimum_artifact_bytes": optimum, "release": release,
    }


def report_arm(rows):
    return {
        **case_totals(rows),
        "provider_completed": sum(row["provider_status"] == "completed" for row in rows),
        "used_wide": sum(row["used_wide"] for row in rows),
        "exact_with_wide": sum(row["exact"] and row["used_wide"] for row in rows),
        "artifact_reads": sum(len(row["artifact_read_path"]) for row in rows),
        "repeated_observed_inspection": sum(row["repeated_observed_inspection"] for row in rows),
    }


def pair_view(row):
    release = row["release"]
    return {
        "exact": row["exact"], "minimum_route": row["minimum_route"], "used_wide": row["used_wide"],
        "artifact_read_path": row["artifact_read_path"], "actual_artifact_bytes": release["read_bytes"],
        "delivered_evidence_bytes": release["evidence_read_bytes"],
        "excess_bytes": row["artifact_excess_bytes"],
        "failure_counts": {release["failure"]: 1} if release["failure"] else {},
    }


def summarize(rows):
    blocks = {}
    for row in rows:
        key = (row["pricing"], row["layout"])
        arms = blocks.setdefault(key, {})
        if row["arm"] in arms:
            raise ValueError("A paired cell has a duplicate model response")
        arms[row["arm"]] = row
    names = sorted({name for _, name in blocks})
    expected = {(price, name) for price in PRICE_ARMS for name in names}
    if (len(names) != len(LAYOUT_INDICES) or set(blocks) != expected
            or any(set(arms) != set(ARMS) for arms in blocks.values())):
        raise ValueError("Every fresh layout requires both prices and both memory forms")

    totals, detail = {}, {}
    for price in PRICE_ARMS:
        matching = [blocks[price, name] for name in names]
        all_exact = [arms for arms in matching if all(row["exact"] for row in arms.values())]
        delta = [arms["old_workflow"]["release"]["read_bytes"] - arms["facts_only"]["release"]["read_bytes"]
                 for arms in all_exact]
        totals[price] = {
            "by_arm": {arm: report_arm([arms[arm] for arms in matching]) for arm in ARMS},
            "paired_layouts": len(names), "joint_exact": len(all_exact),
            "old_only_exact": sum(arms["old_workflow"]["exact"] and not arms["facts_only"]["exact"]
                                  for arms in matching),
            "facts_only_exact": sum(arms["facts_only"]["exact"] and not arms["old_workflow"]["exact"]
                                    for arms in matching),
            "old_only_minimum": sum(arms["old_workflow"]["minimum_route"] and not arms["facts_only"]["minimum_route"]
                                    for arms in matching),
            "facts_only_minimum": sum(arms["facts_only"]["minimum_route"] and not arms["old_workflow"]["minimum_route"]
                                      for arms in matching),
            "old_minus_facts_artifact_bytes_joint_exact": sum(delta) if delta else None,
            "median_old_minus_facts_artifact_bytes_joint_exact": median(delta) if delta else None,
            "old_costs_more_joint_exact": sum(item > 0 for item in delta),
            "old_costs_less_joint_exact": sum(item < 0 for item in delta),
            "equal_cost_joint_exact": sum(item == 0 for item in delta),
            "identical_ordered_route_joint_exact": sum(
                arms["old_workflow"]["artifact_read_path"] == arms["facts_only"]["artifact_read_path"]
                for arms in all_exact),
            "same_artifacts_joint_exact": sum(
                Counter(arms["old_workflow"]["artifact_read_path"]) == Counter(arms["facts_only"]["artifact_read_path"])
                for arms in all_exact),
        }
        detail[price] = [
            {"layout": name, "graph_minimum_artifact_bytes": arms["facts_only"]["graph_minimum_artifact_bytes"],
             **{arm: pair_view(arms[arm]) for arm in ARMS}}
            for name, arms in zip(names, matching, strict=True)
        ]

    lower, higher = PRICE_ARMS
    switch = {}
    for arm in ARMS:
        contrasts = [(blocks[lower, name][arm], blocks[higher, name][arm]) for name in names]
        successes = [(low, high) for low, high in contrasts if low["exact"] and high["exact"]]
        switch[arm] = {
            "layouts": len(names),
            "exact_at_both_prices": len(successes),
            "minimum_at_both_prices": sum(low["minimum_route"] and high["minimum_route"] for low, high in contrasts),
            "wide_to_narrow_joint_exact": sum(low["used_wide"] and not high["used_wide"] for low, high in successes),
            "wide_at_both_prices_joint_exact": sum(low["used_wide"] and high["used_wide"] for low, high in successes),
        }
    return {**totals, "price_switch": switch}, detail


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    root = parser.parse_args().output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    cases = layouts(root)
    proof = build.create(root / "graph-fixtures.json", {
        "layouts": cases, "verified_reference_routes": 4 * len(cases), "model_calls": 0, "price_margin_bytes": GAP,
    })
    print(json.dumps({"layouts": len(cases), "verified_reference_routes": 4 * len(cases),
                      "model_calls": 0, "proof_sha256": proof["sha256"]}))


if __name__ == "__main__":
    main()
