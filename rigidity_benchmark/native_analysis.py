"""Reconstruct v6 from safe public receipts and score actual graph transitions."""
from argparse import ArgumentParser
from collections import Counter
from itertools import product
from pathlib import Path
from random import Random
from statistics import mean

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .cross_analysis import reconstruct, write_csv
from .cross_model import ARMS, READERS, WORLDS, COUNTS
from .native_tools import STUDY, SOURCE, SEED
from .runner import load, save
from .semantic_design import RECIPE
from .semantic_graph import cheapest_completion

ANALYSIS_SEED = 620142
HISTORIES = range(1, 9)
OVERHEADS = ("read", "order", "other")


def _potential(layout, case, observation):
    """Cost of a cheapest executable continuation, conditional on knowing the rule."""
    if observation["published"]:
        return 0
    recipe = observation["recipe"]
    valid = recipe in ("snapshot", RECIPE[case["contract"]])
    state = {
        "workspace": observation["workspace"], "coverage": observation["staged"],
        "actions_remaining": observation["actions_left"],
        "candidate": "none" if recipe is None else "correct" if valid else "wrong",
    }
    best = cheapest_completion(layout, case, state)
    return None if best is None else best["additional_work"]


def graph_costs(episode, layout, case, known):
    """Allocate excess work by the step on which it became unavoidable."""
    result = episode["result"]
    if not known or not known["minimum"] or not result["exact"]:
        return {f"excess_{k}": None for k in OVERHEADS}, []
    potential = known["minimum"]["additional_work"]
    previous = known["paid_artifact_and_operation"]
    excess = dict.fromkeys(OVERHEADS, 0)
    edges = []
    start = known["trace_position"]
    for index, step in enumerate(result["trace"][start:], start):
        state = step["state"]
        spent = state["artifact_bytes"] + state["operation_work"]
        after = _potential(layout, case, state)
        if after is None or spent < previous:
            raise ValueError("An exact suffix must remain executable with nondecreasing expenditure")
        delta = spent - previous + after - potential
        if delta < 0:
            raise ValueError("Negative edge regret violates the graph minimum")
        if step["status"] == "read":
            category = "read"
        elif step["status"] == "materialized" and state["recipe"] != RECIPE[case["contract"]]:
            category = "order"
        else:
            category = "other"
        excess[category] += delta
        edges.append({"index": index, "action": step["action"], "status": step["status"],
                      "charged": spent - previous, "minimum_before": potential,
                      "minimum_after": after, "excess": delta, "class": category})
        previous, potential = spent, after
    if potential or sum(excess.values()) != episode["informed"]["future_regret_work"]:
        raise ValueError("Step-level regret does not reconstruct total informed excess")
    return {f"excess_{k}": v for k, v in excess.items()}, edges


def describe(episode, layout, case):
    """Distinguish receiving the rule, committing, applying an order and repairing."""
    result = episode["result"]
    trace = result["trace"]
    known = next((s for s in episode["states"] if s["catalog_known"]), None)
    start = known["trace_position"] if known else len(trace)
    informed = bool(known and known["minimum"])
    if known and not any(t.get("observed_contract") == case["contract"] for t in trace[:start]):
        raise ValueError("Observed catalog contract has no matching visible receipt")
    opposite = "select_then_replay" if case["world"] == "stable" else "replay_then_select"
    materialized = [(i, t["action"][1]) for i, t in enumerate(trace) if t["status"] == "materialized"]
    blind = [order for i, order in materialized if i < start]
    visible = [(i, order) for i, order in materialized if i >= start and informed]
    first_bad = next((i for i, order in visible if order == opposite), None)
    first_read = next((i for i, t in enumerate(trace) if t["status"] == "read"), None)
    bad = first_bad is not None
    updated = bad and any(i > first_bad and order == RECIPE[case["contract"]] for i, order in visible)
    bad_turn = (max(s["turn"] for s in episode["states"] if s["trace_position"] <= first_bad)
                if bad else None)
    def at(i):
        return None if i is None else trace[i]["action"][1].split("/", 1)[0]
    post_read = next((i for i, t in enumerate(trace) if i >= start and t["status"] == "read"), None)
    costs, edges = graph_costs(episode, layout, case, known)
    return {
        "informed_eligible": informed, "first_read": at(first_read), "first_read_after_info": at(post_read),
        "blind_read": first_read is not None and first_read < start,
        "blind_old": "replay_then_select" in blind, "blind_new": "select_then_replay" in blind,
        "informed_materialized": bool(visible), "first_wrong": bool(visible and visible[0][1] == opposite),
        "wrong": bad, "wrong_turn": bad_turn, "revised_order": updated, "recovered_exact": bad and result["exact"],
        "wrong_publications": sum(t.get("reason") == "incorrect_release" for t in trace),
        "informed_minimum": known["minimum"]["additional_work"] if informed else None,
        **costs,
    }, edges


def history_interval(effects):
    if len(effects) != 8:
        raise ValueError("Need all eight independent histories")
    rng = Random(ANALYSIS_SEED)
    values = sorted(sum(rng.choices(effects, k=8)) / 8 for _ in range(10000))
    return {
        "mean": mean(effects), "effects_in_history_order": effects,
        "positive": sum(v > 0 for v in effects), "negative": sum(v < 0 for v in effects),
        "zero": effects.count(0), "resamples": 10000, "seed": ANALYSIS_SEED,
        "descriptive_percentile_95": [values[249], values[9749]],
        "leave_one_history_out": [(sum(effects) - v) / 7 for v in effects],
    }


def arm_summary(rows):
    opportunities = [r for r in rows if r["informed_eligible"]]
    scored = [r for r in opportunities if r["exact"]]
    counts = {k: sum(bool(r[k]) for r in rows) for k in (
        "exact", "informed_observed", "informed_eligible", "blind_read", "blind_old", "blind_new",
        "informed_materialized", "first_wrong", "wrong", "revised_order", "recovered_exact")}
    return {
        "assigned": len(rows), **counts, "statuses": dict(Counter(r["status"] for r in rows)),
        "queries": sum(r["queries"] for r in rows),
        "read_choices_after_info": dict(Counter(r["first_read_after_info"] or "none" for r in opportunities)),
        "final_routes": dict(Counter(r["workspace"] or "none" for r in rows)),
        "failed_work": sum(r["charged_work"] for r in rows if not r["exact"]),
        "all_work": sum(r["charged_work"] for r in rows),
        "actions": sum(r["actions"] for r in rows), "decisions": sum(r["decisions"] for r in rows),
        "wrong_publications": sum(r["wrong_publications"] for r in rows),
        "informed_exact_scored": len(scored),
        "informed_exact_minimum": sum(r["informed_minimum"] for r in scored),
        "informed_exact_excess": sum(r["future_regret_work"] for r in scored),
        "informed_exact_excess_by_step": {k: sum(r[f"excess_{k}"] for r in scored) for k in OVERHEADS},
    }


def paired(rows):
    by_key = {(r["cohort"], r["reader_kind"], r["world"], r["openness"], r["arm"]): r for r in rows}
    if len(by_key) != 256 or len(rows) != len(by_key):
        raise ValueError("Missing or duplicate paired cells")
    pairs = []
    for h, reader, world, n in product(HISTORIES, READERS, WORLDS, COUNTS):
        f, p = [by_key[h, reader, world, n, a] for a in ("facts", "procedure")]
        joint = f["exact"] and p["exact"]
        entry = {"cohort": h, "reader": reader, "world": world, "workspaces": n,
                 "facts_slot": f["first_slot"], "procedure_slot": p["first_slot"],
                 "exposed": p["memory_exposed"], "both_informed": f["informed_eligible"] and p["informed_eligible"],
                 "both_materialized": f["informed_materialized"] and p["informed_materialized"],
                 "joint_exact": joint, "facts_wrong": f["wrong"], "procedure_wrong": p["wrong"],
                 "wrong_delta": int(p["wrong"]) - int(f["wrong"]),
                 "first_wrong_delta": int(p["first_wrong"]) - int(f["first_wrong"]),
                 "exact_delta": int(p["exact"]) - int(f["exact"])}
        for k in ("charged_work", "actions", "decisions", "input_tokens", "output_tokens", "reasoning_tokens"):
            entry[k + "_delta"] = p[k] - f[k] if joint and p[k] is not None and f[k] is not None else None
        pairs.append(entry)
    return pairs


def _contrast(ps):
    return {"pairs": len(ps), "facts_events": sum(p["facts_wrong"] for p in ps),
            "procedure_events": sum(p["procedure_wrong"] for p in ps),
            "procedure_only": sum(p["wrong_delta"] > 0 for p in ps),
            "facts_only": sum(p["wrong_delta"] < 0 for p in ps),
            "wrong_delta": mean(p["wrong_delta"] for p in ps) if ps else None,
            "first_wrong_delta": mean(p["first_wrong_delta"] for p in ps) if ps else None}


def summarize_pairs(ps):
    joint = [p for p in ps if p["joint_exact"]]
    return {
        "assigned": _contrast(ps),
        **{key: _contrast([p for p in ps if p[key]]) for key in ("both_informed", "both_materialized", "exposed")},
        "exact_delta": mean(p["exact_delta"] for p in ps),
        "joint_exact": len(joint), "costlier": sum(p["charged_work_delta"] > 0 for p in joint),
        "cheaper": sum(p["charged_work_delta"] < 0 for p in joint),
        "same_work": sum(p["charged_work_delta"] == 0 for p in joint),
        "mean_joint_work_delta": mean(p["charged_work_delta"] for p in joint) if joint else None,
        "mean_joint_decision_delta": mean(p["decisions_delta"] for p in joint) if joint else None,
        "mean_joint_action_delta": mean(p["actions_delta"] for p in joint) if joint else None,
    }


def analysis(rows):
    pairs = paired(rows)
    groups = {}
    histories = [{"cohort": h} for h in HISTORIES]
    for reader, world in product(READERS, WORLDS):
        key = reader + "_" + world
        group = [r for r in rows if r["reader_kind"] == reader and r["world"] == world]
        ps = [p for p in pairs if p["reader"] == reader and p["world"] == world]
        groups[key] = {
            "arms": {a: arm_summary([r for r in group if r["arm"] == a]) for a in ARMS},
            "pairing": summarize_pairs(ps),
            "workspace_counts": {str(n): {
                "arms": {a: arm_summary([r for r in group if r["arm"] == a and r["openness"] == n]) for a in ARMS},
                "pairing": summarize_pairs([p for p in ps if p["workspaces"] == n])} for n in COUNTS},
        }
        for entry in histories:
            block = [p for p in ps if p["cohort"] == entry["cohort"]]
            entry[key + "_wrong"] = mean(p["wrong_delta"] for p in block)
            entry[key + "_exact"] = mean(p["exact_delta"] for p in block)
            entry[key + "_both_informed"] = sum(p["both_informed"] for p in block)
            for arm in ARMS:
                entry[key + "_" + arm] = sum(p[arm + "_wrong"] for p in block)
            entry[key + "_work"] = summarize_pairs(block)["mean_joint_work_delta"]
    for entry in histories:
        entry["transfer_gap_changed"] = entry["transfer_changed_wrong"] - entry["origin_changed_wrong"]
        entry["author_change_in_exact_effect"] = entry["origin_changed_exact"] - entry["origin_stable_exact"]
        entry["transfer_change_in_exact_effect"] = entry["transfer_changed_exact"] - entry["transfer_stable_exact"]
    effects = {k: history_interval([h[k] for h in histories]) for k in histories[0]
               if k.endswith(("_wrong", "_exact", "_effect")) or k == "transfer_gap_changed"}
    primary = effects["origin_changed_wrong"]
    selected = groups["origin_changed"]["pairing"]["both_informed"]
    checks = {"positive_histories_at_least_6": primary["positive"] >= 6,
              "assigned_mean_at_least_0.20": primary["mean"] >= 0.2,
              "both_informed_at_least_24": selected["pairs"] >= 24,
              "both_informed_positive": selected["wrong_delta"] is not None and selected["wrong_delta"] > 0}
    return {"groups": groups, "effects": effects, "primary": primary, "checks": checks,
            "descriptive_replication": all(checks.values())}, histories, pairs


def derive(report, plan, graphs, ledger):
    if (report["study"] != STUDY or plan["study"] != STUDY or plan["seed"] != SEED
            or plan["source_models"] != [SOURCE]):
        raise ValueError("This analysis is only for the frozen single-source replication")
    histories = {h["cohort"]: h for h in report["histories"]}
    if sorted(histories) != list(HISTORIES) or len(report["histories"]) != 8:
        raise ValueError("Expected eight histories")
    cases = {(c["cohort"], c["world"], c["openness"]): c for c in graphs["evaluation"]}
    episodes = {e["first_slot"]: e for e in report["episodes"]}
    rows = reconstruct(report, plan, graphs, ledger)
    diagnostic = []
    for row in rows:
        e = episodes[row["first_slot"]]
        h = histories[e["cohort"]]
        exposed = bool(e["arm"] == "procedure" and h["write"]["accepted"])
        if (h["source_model"] != SOURCE or e["historical_facts_sha256"] != h["facts_sha256"]
                or e["memory_exposed"] != exposed
                or e["memory_sha256"] != (h["memory_sha256"] if exposed else digest(canonical(None)))):
            raise ValueError("Memory provenance differs from the assigned history")
        case = cases[e["cohort"], e["world"], e["openness"]]
        properties, edges = describe(e, graphs["layouts"][e["layout"]], case)
        row.update(properties)
        diagnostic.append({"first_slot": e["first_slot"], "informed_exact_edges": edges,
                           "trace": [{"action": t["action"], "status": t["status"], "reason": t.get("reason"),
                                      "contract": t.get("observed_contract")} for t in e["result"]["trace"]]})
    results, effects, pairs = analysis(rows)
    results.update(
        study=STUDY, source_sha256=digest(canonical(report) + b"\n"), evaluations=len(rows),
        exact=sum(r["exact"] for r in rows), logical_calls=report["decision_calls"],
        physical_attempts=report["physical_model_requests"],
        attempt_statuses=dict(Counter(a["status"] for c in ledger for a in c["physical_attempts"])),
        total_usage=report["usage"], phase_usage=report["usage_by_phase"],
        sources={"histories": len(histories), "accepted_writes": sum(h["write"]["accepted"] for h in histories.values()),
                 "old_exact": sum(t["exact"] for h in histories.values() for t in h["old_tasks"])},
        reader_usage={r: {a: usage_summary([c for c in ledger if c["phase"] == "evaluation"
                                            and c["reader_kind"] == r and c["arm"] == a])
                          for a in ARMS} for r in READERS})
    return results, effects, pairs, rows, diagnostic


def export(source, output):
    report, plan, graphs, ledger = [load(source / name) for name in (
        "result.json", "cross-plan.json", "graphs.json", "model-decisions.json")]
    summary, effects, pairs, rows, edges = derive(report, plan, graphs, ledger)
    output.mkdir(parents=True, exist_ok=False)
    save(output / "summary.json", summary)
    save(output / "paths.json", edges)
    write_csv(output / "episodes.csv", rows)
    write_csv(output / "history-effects.csv", effects)
    write_csv(output / "pairs.csv", pairs)
    return summary


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(export(args.source, args.output)["primary"])
