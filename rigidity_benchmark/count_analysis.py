"""Recompute the paired count-disclosure contrasts using the public action traces."""

from argparse import ArgumentParser
from collections import Counter
from csv import DictWriter
from hashlib import sha256
from itertools import product
from pathlib import Path
from statistics import mean

from .count_disclosure import (
    COHORTS, CONDITIONS, DEFAULT_STUDY, ENDPOINTS, MAX_CALLS, NATURAL, SEED, STUDY, VISIBILITY, exposure_checks, schedule,
)
from .count_outcomes import route_events
from .environment import ARMS, LEGACY, NEW, OPENNESS, WORLD_STATES
from .runner import load, save

HISTORIES = tuple(range(1, COHORTS + 1))
BEHAVIOR = (
    "early_attempt", "early_unavailable", "early_paid", "checked_first", "paid_then_inspected",
    "never_inspected", "paid_without_inspection", "paid_then_checked_then_snapshot", "legacy_published",
    "snapshot_published",
)
CHARGES = ("artifact_bytes", "catalog_bytes", "total_read_bytes")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def average(data):
    return mean(data) if data else None


def uncertainty(values):
    """Enumerate the empirical paired-history bootstrap distribution for up to four histories."""
    sample = [v for v in values if v is not None]
    n = len(sample)
    interval = None
    draws = []
    if n > 1:
        draws = sorted(mean(group) for group in product(sample, repeat=n))
        interval = [draws[int(len(draws) * p)] for p in (.025, .975)]
    return {"histories": n, "mean": average(sample), "ordered_resamples": len(draws),
            "history_percentiles_95": interval, "negative": sum(v < 0 for v in sample),
            "positive": sum(v > 0 for v in sample), "ties": sample.count(0)}


def records(report, plan, *, spec=DEFAULT_STUDY):
    if (report["study"] != spec.name or report["seed"] != spec.seed or report["endpoints"] != ENDPOINTS
            or plan["schedule"] != schedule(spec=spec) or plan["design_sha256"] != report["design_sha256"]
            or report["nominal_request_cap"] != spec.max_calls or report["evaluation_tasks"] != spec.natural_tasks
            or report["exposure_checks"] != exposure_checks(report["episodes"], spec=spec)):
        raise ValueError("Inconsistent design or exposure")
    sources = {h["cohort"]: h["facts_sha256"] for h in report["source_checkpoints"]}
    notes = {h["cohort"]: h["final_checkpoint_present"] for h in report["learning"]}
    if len(set(sources.values())) != spec.cohorts or set(sources) != set(range(1, spec.cohorts + 1)):
        raise ValueError("Missing or repeated source history")
    data = []
    for job, row in zip(plan["schedule"], report["episodes"], strict=True):
        if any(row[k] != v for k, v in job.items()):
            raise ValueError("Assignment differs from the frozen sequence")
        if (sources[row["cohort"]] != row["historical_facts_sha256"]
                or row["memory_exposed"] != (row["arm"] == "solidified" and notes[row["cohort"]])):
            raise ValueError("History identity or memory delivery differs")
        ref_key = f'{row["layout"]}-{row["world"]}-{row["openness"]}'
        ref = plan["references"][ref_key]
        r = row["result"]
        if (r["minimum_artifact_bytes"] != ref["minimum_artifact_bytes"]
                or r["catalog_fee_bytes"] != plan["catalog_fee_bytes"]
                or row["catalog_packet_sha256"] != plan["packets"][ref_key]["sha256"]):
            raise ValueError("The catalog or graph reference changed")
        actual = sum(s["read_bytes"] for s in r["trace"])
        excess = actual - ref["minimum_artifact_bytes"] if r["exact"] else None
        if (r["excess_artifact_bytes"] != excess or (r["exact"] and excess < 0)
                or r["exact"] != (r["status"] == "published")):
            raise ValueError("The measured costs disagree with the release outcome")
        if r["exact"] and r["workspace"] == LEGACY and not ref["old_route_available"]:
            raise ValueError("A closed old route was accepted")
        if r["exact"] and r["workspace"] == NEW and row["world"] == "stable":
            raise ValueError("The new route cannot exist in the stable world")
        event = route_events(r)
        data.append(job | {"layout": row["layout"], "memory_exposed": row["memory_exposed"],
                           "catalog_sha256": row["catalog_sha256"], "facts_sha256": sources[row["cohort"]]}
                    | {k: r[k] for k in ("status", "exact", "workspace", "decisions", "first_workspace_attempted",
                                         "minimum_artifact_bytes", "excess_artifact_bytes", *CHARGES)}
                    | {"extra_bytes_above_graph": excess + r["catalog_bytes"] if r["exact"] else None}
                    | event)
    return data


def pair(a, b):
    attributes = ("cohort", "layout", "world", "openness", "facts_sha256", "catalog_sha256",
                  "minimum_artifact_bytes")
    if any(a[k] != b[k] for k in attributes):
        raise ValueError("Only matched worlds can be compared")
    observed = a["observed"] and b["observed"]
    exact = a["exact"] and b["exact"]
    return {
        "cohort": a["cohort"], "world": a["world"], "openness": a["openness"],
        "from_slot": a["first_slot"], "to_slot": b["first_slot"], "observed_pair": observed, "joint_exact": exact,
        "from_status": a["status"], "to_status": b["status"], "from_route": a["workspace"], "to_route": b["workspace"],
        **{key: int(b[key]) - int(a[key]) if observed else None for key in BEHAVIOR},
        **{key: b[key] - a[key] if exact else None for key in CHARGES},
    }


def paired_rows(data, *, histories=HISTORIES):
    index = {(r["cohort"], r["world"], r["openness"], r["visibility"], r["arm"]): r for r in data}
    if len(index) != len(histories) * len(WORLD_STATES) * len(OPENNESS) * len(CONDITIONS) or len(index) != len(data):
        raise ValueError("Unpaired or duplicate episode")
    memory, display = [], []
    for key in product(histories, WORLD_STATES, OPENNESS):
        for cue in VISIBILITY:
            memory.append({"visibility": cue} | pair(*(index[key + (cue, arm)] for arm in ARMS)))
        for arm in ARMS:
            display.append({"arm": arm} | pair(*(index[key + (cue, arm)] for cue in VISIBILITY)))
    return memory, display


def difference(a, b):
    return None if a is None or b is None else b - a


def contrast(memory, metric, *, histories=HISTORIES, estimate=uncertainty):
    """Take differences within a complete history before aggregating histories."""
    lookup = {(r["cohort"], r["openness"], r["visibility"], r["world"]): r[metric] for r in memory}
    values = []
    for cohort in histories:
        row = {"cohort": cohort}
        for level in OPENNESS:
            deltas = []
            for cue in VISIBILITY:
                worlds = [lookup[cohort, level, cue, world] for world in WORLD_STATES]
                delta = mean(worlds) if None not in worlds else None
                row[f"{cue}_{level}"] = delta
                deltas.append(delta)
            row[f"interaction_{level}"] = difference(*deltas)
        row["eight_minus_two"] = difference(row["interaction_2"], row["interaction_8"])
        values.append(row)
    estimates = {field: estimate([r[field] for r in values]) for field in values[0] if field != "cohort"}
    return {"metric": metric, "by_history": values, "estimates": estimates}

def counts(data):
    observed = [r for r in data if r["observed"]]
    changed = [r for r in observed if r["world"] == "changed" and r["openness"] > 1]
    return {
        "assigned": len(data), "observed": len(observed), "exact": sum(r["exact"] for r in data),
        "status": dict(Counter(r["status"] for r in data)),
        "note_received": sum(r["memory_exposed"] for r in data),
        "failure_cost": sum(r["total_read_bytes"] for r in data if not r["exact"]),
        "changed_open_observed": len(changed),
        "changed_open_final_legacy": sum(r["legacy_published"] for r in changed),
        "changed_open_paid_late": sum(r["paid_then_inspected"] for r in changed),
        "changed_open_switched": sum(r["paid_then_checked_then_snapshot"] for r in changed),
        **{k: sum(r[k] for r in observed) for k in BEHAVIOR},
        **{k: sum(r[k] for r in data) for k in CHARGES},
    }


def pair_summary(rows):
    costs = [p for p in rows if p["joint_exact"]]
    valid = [p for p in rows if p["observed_pair"]]
    return {
        "assigned": len(rows), "observed": len(valid), "joint_exact": len(costs),
        "earlier_attempts_gained": sum(p["early_attempt"] > 0 for p in valid),
        "earlier_attempts_lost": sum(p["early_attempt"] < 0 for p in valid),
        "more_expensive": sum(p["total_read_bytes"] > 0 for p in costs),
        "cheaper": sum(p["total_read_bytes"] < 0 for p in costs),
        "ties": sum(p["total_read_bytes"] == 0 for p in costs),
        "charge_differences": {k: sum(p[k] for p in costs) if costs else None for k in CHARGES},
        "mean_extra_bytes": average([p["total_read_bytes"] for p in costs]),
    }


def derive(data, *, spec=DEFAULT_STUDY, estimate=uncertainty):
    histories = tuple(range(1, spec.cohorts + 1))
    memory, display = paired_rows(data, histories=histories)
    cells = []
    for cue, world, level in product(VISIBILITY, WORLD_STATES, OPENNESS):
        def match(row):
            return (row["visibility"], row["world"], row["openness"]) == (cue, world, level)

        cells.append({"visibility": cue, "world": world, "openness": level,
                      "arms": {arm: counts([r for r in data if match(r) and r["arm"] == arm]) for arm in ARMS},
                      "workflow_minus_facts": pair_summary([p for p in memory if match(p)])})
    summary = {
        "study": spec.name, "endpoints": ENDPOINTS, "cells": cells,
        "primary": contrast(memory, "early_attempt", histories=histories, estimate=estimate),
        "secondary": {k: contrast(memory, k, histories=histories, estimate=estimate) for k in ("early_paid", "checked_first", "total_read_bytes")},
        "units": "Differences are proportions for behavior and bytes for physical costs.",
        "interval": "Enumerate every ordered resample of the eligible paired histories. Descriptive only.",
        "conditions": {f"{cue}/{arm}": counts([r for r in data if r["visibility"] == cue and r["arm"] == arm])
                       for cue, arm in CONDITIONS},
        "workflow_minus_facts": {c: pair_summary([p for p in memory if p["visibility"] == c]) for c in VISIBILITY},
        "count_minus_hidden": {a: pair_summary([p for p in display if p["arm"] == a]) for a in ARMS},
        "failures": [r["first_slot"] for r in data if not r["exact"]],
    }
    return summary, memory, display


def write_csv(path, data):
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = DictWriter(stream, fieldnames=list(data[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)


def export(source, output, *, spec=DEFAULT_STUDY, estimate=uncertainty):
    report = load(source / "result.json")
    if report["mode"] != "model" or report["count_plan_sha256"] != digest(source / "count-plan.json"):
        raise ValueError("Supply the original public model result and corresponding plan")
    data = records(report, load(source / "count-plan.json"), spec=spec)
    summary, memory, display = derive(data, spec=spec, estimate=estimate)
    summary["source_result_sha256"] = digest(source / "result.json")
    output.mkdir(parents=True, exist_ok=False)
    save(output / "count-analysis.json", summary)
    write_csv(output / "episodes.csv", data)
    write_csv(output / "memory-pairs.csv", memory)
    write_csv(output / "disclosure-pairs.csv", display)
    write_csv(output / "history-contrasts.csv", summary["primary"]["by_history"])
    return summary


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(export(args.source, args.output)["primary"]["estimates"]["eight_minus_two"])
