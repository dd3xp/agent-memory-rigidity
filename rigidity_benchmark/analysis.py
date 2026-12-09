"""Paired effects for openness and environment change."""

from collections import Counter
from itertools import product
from statistics import mean

from .environment import ARMS, COHORTS, LEGACY, OPENNESS, WORLD_STATES


def summarize(rows, *, catalog_optional=False, cohorts=COHORTS):
    matched = {}
    for row in rows:
        key = row["cohort"], row["openness"], row["world"]
        pair = matched.setdefault(key, {})
        if row["arm"] in pair:
            raise ValueError("The same task-arm assignment appears twice")
        pair[row["arm"]] = row
    expected = set(product(range(1, cohorts + 1), OPENNESS, WORLD_STATES))
    if set(matched) != expected or any(set(pair) != set(ARMS) for pair in matched.values()):
        raise ValueError("The full paired openness and environment grid is required")

    pairs = []
    for (cohort, openness, world), pair in sorted(matched.items()):
        facts, treatment = (pair[arm] for arm in ARMS)
        for key in ("layout", "historical_facts_sha256", "catalog_sha256"):
            if facts[key] != treatment[key]:
                raise ValueError("A memory comparison changed the actual task, history or evidence")
        control, fixed = facts["result"], treatment["result"]
        catalog_reference = "catalog_fee_bytes" if catalog_optional else "catalog_bytes"
        if (control["minimum_artifact_bytes"], control[catalog_reference]) != (
                fixed["minimum_artifact_bytes"], fixed[catalog_reference]):
            raise ValueError("The matched byte reference or offered catalog price differs")
        observed = all(not row["status"].startswith("provider_") for row in (control, fixed))
        joint = observed and control["exact"] and fixed["exact"]
        legacy_opportunity = world == "changed" and openness > 1
        pairs.append({
            "cohort": cohort, "layout": facts["layout"], "world": world, "openness": openness,
            "observed_pair": observed, "joint_exact": joint, "workflow_exposed": treatment["memory_exposed"],
            "success_effect": int(fixed["exact"]) - int(control["exact"]) if observed else None,
            "artifact_bytes_saved": control["artifact_bytes"] - fixed["artifact_bytes"] if joint else None,
            "legacy_publish_effect": (
                int(fixed["legacy_published"]) - int(control["legacy_published"])
                if observed and legacy_opportunity else None),
            "closed_unavailable_legacy_effect": (
                int(fixed["legacy_unavailable_attempted"]) - int(control["legacy_unavailable_attempted"])
                if observed and world == "changed" and openness == 1 else None),
        })

    cells = []
    for openness, world in product(OPENNESS, WORLD_STATES):
        selected = [pair for pair in pairs if pair["openness"] == openness and pair["world"] == world]
        values = {
            key: [pair[key] for pair in selected if pair[key] is not None]
            for key in ("success_effect", "artifact_bytes_saved", "legacy_publish_effect",
                        "closed_unavailable_legacy_effect")
        }
        by_arm = {}
        for arm in ARMS:
            results = [r["result"] for r in rows if (r["openness"], r["world"], r["arm"]) == (openness, world, arm)]
            by_arm[arm] = {
                "assigned": len(results), "exact": sum(r["exact"] for r in results),
                "optimal": sum(r["excess_artifact_bytes"] == 0 for r in results),
                "legacy_published": sum(r["legacy_published"] for r in results),
                "legacy_unavailable_attempted": sum(r["legacy_unavailable_attempted"] for r in results),
                "outcomes": dict(Counter(r["status"] for r in results)),
            }
        cells.append({
            "world": world, "openness": openness, "paired_cohorts": len(selected),
            "observed_pairs": sum(pair["observed_pair"] for pair in selected),
            "joint_exact": sum(pair["joint_exact"] for pair in selected),
            "exposed": sum(pair["workflow_exposed"] for pair in selected),
            **{key: mean(value) if value else None for key, value in values.items()},
            "by_arm": by_arm,
        })
    return cells, pairs


def usage_summary(calls):
    fields = ("input_tokens", "output_tokens", "reasoning_tokens")
    summary = {}
    for call in calls:
        target = summary.setdefault(call["model"], {
            "decisions": 0, "physical_requests": 0, "reported": dict.fromkeys(fields, 0),
            "unknown": dict.fromkeys(fields, 0), "attempt_status": {},
        })
        target["decisions"] += 1
        for attempt in call["physical_attempts"]:
            target["physical_requests"] += 1
            status = attempt["status"]
            target["attempt_status"][status] = target["attempt_status"].get(status, 0) + 1
            for key in fields:
                number = attempt["usage"].get(key)
                if type(number) is int and number >= 0:
                    target["reported"][key] += number
                else:
                    target["unknown"][key] += 1
    return summary


def public_report(report, audit):
    return {
        key: report[key] for key in (
            "protocol", "seed", "memory_adapter", "author", "reader", "design_sha256", "mode", "cohorts",
            "training_tasks", "evaluation_tasks", "nominal_request_cap", "decision_calls", "physical_model_requests",
            "summary", "paired",
        )
    } | {
        "usage": usage_summary(audit),
        "training": [{
            "cohort": item["cohort"], "frozen_memory_sha256": item["frozen_memory_sha256"],
            "outcomes": [{
                key: task[key] for key in (
                    "layout", "openness", "exact", "writer_status", "memory_write_accepted", "received_previous_memory",
                    "input_checkpoint_sha256", "checkpoint_sha256")
            } | {"artifact_bytes": task["task"]["artifact_bytes"], "read_path": task["task"]["read_path"]}
               for task in item["outcomes"]],
        } for item in report["training"]],
        "episodes": [{
            key: row[key] for key in ("layout", "cohort", "world", "openness", "arm", "memory_exposed",
                                     "catalog_sha256", "historical_facts_sha256")
        } | {"result": {key: row["result"][key] for key in (
            "exact", "status", "output_sha256", "workspace", "artifact_bytes", "catalog_bytes",
            "minimum_artifact_bytes", "excess_artifact_bytes", "legacy_published",
            "legacy_attempted", "legacy_unavailable_attempted", "read_path")}} for row in report["rows"]],
    }
