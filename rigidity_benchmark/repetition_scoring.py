"""Independent trajectory reconstruction for old releases and held-out assignments."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .competitive_scoring import projection as evaluation_projection, public_action, replay
from .cross_analysis import safe_step
from .repetition import exposure_checks
from .repetition_design import (
    BLOCKS, CALL_CAP, COHORTS, EVALUATIONS, SOURCE, STUDY, allowed_slots, assignments,
    identity, instance, open_design, prepare,
)
from .semantic_design import MAX_TURNS, RECIPE


def projection(report):
    """Publish only executable prefixes, state boundaries and hashes for both learning tasks."""
    public = evaluation_projection(report, {})
    for episode in public["episodes"]:
        for state in episode["states"]:
            state.pop("tool_feedback", None)
    for src, out in zip(report["histories"], public["histories"], strict=True):
        for old, row in zip(src["outcomes"], out["old_tasks"], strict=True):
            trace = [safe_step(e) | {"action": public_action(e)} for e in old["result"]["trace"]]
            row["episode"] = {k: deepcopy(old[k]) for k in (
                "first_slot", "initial_request_sha256", "initial_content_sha256", "final_state", "layout",
            )}
            row["episode"].update(
                states=[{k: v for k, v in s.items() if k != "tool_feedback"} for s in old["states"]],
                result=old["result"] | {"trace": trace},
            )
    return public


def checked_calls(report, plan, ledger):
    expected = {"study": STUDY, "blocks": BLOCKS, "cohorts": COHORTS, "decision_ceiling": CALL_CAP,
                "learning_tasks": 2 * COHORTS, "memory_writes": COHORTS, "evaluation_tasks": EVALUATIONS,
                "plan_sha256": digest(canonical(plan) + b"\n"), "design_sha256": plan["design_sha256"],
                "exposure_checks": exposure_checks(report["episodes"]), "decision_calls": len(ledger),
                "physical_model_requests": sum(len(c["physical_attempts"]) for c in ledger),
                "usage": usage_summary(ledger),
                "usage_by_phase": {p: usage_summary([c for c in ledger if c["phase"] == p])
                                   for p in ("learning", "memory", "evaluation")}}
    calls = {c["slot"]: c for c in ledger}
    if len(ledger) != len(calls) or any(report[k] != v for k, v in expected.items()):
        raise ValueError("Study, costs or decision count mismatch")
    if report["mode"] not in ("model", "scripted") or any(
        bool(c["physical_attempts"]) != (report["mode"] == "model") for c in ledger
    ):
        raise ValueError("Physical decisions and mode disagree")
    owners = allowed_slots(plan)
    for key, c in calls.items():
        if key not in owners or any(c[k] != v for k, v in owners[key].items()):
            raise ValueError("Unregistered request owner")
    return calls


def learning(root, case, old, calls):
    """Use the same physical replay as for evaluation. Learning has no arm or probe."""
    start = (case["cohort"] - 1) * 7 + (case["release"] - 1) * MAX_TURNS + 1
    ep = old["episode"]
    if old["first_slot"] != start or ep["first_slot"] != start or ep["layout"] != case["layout"]:
        raise ValueError("Unmatched old release")
    index = {"first_slot": start, "world": case["world"], "probe": "natural", "cohort": case["cohort"]}
    local = {}
    for i in range(len(ep["states"])):
        key = f"formal-{start+i:04d}"
        if key not in calls or calls[key]["phase"] != "learning":
            raise ValueError("Missing old release decision")
        local[key] = calls.pop(key) | index
    reconstruction = ep | index | {"anchor": case["anchor"], "catalog_sha256": case["catalog"]["sha256"],
                                   "memory_exposed": False}
    actual = replay(instance(root, case), reconstruction, index, local)
    slots = [e["state"]["workspace"] for e in ep["result"]["trace"] if e["status"] == "read"]
    if (local or old["paid_slots"] != slots or old["final_slot"] != actual["workspace"]
            or old["final_order"] != actual["recipe"]
            or old["output_sha256"] != (case["target_sha256"] if actual["exact"] else None)
            or any(old[k] != actual[k] for k in ("exact", "status", "charged_work"))):
        raise ValueError("Old route or success differs from reconstructed evidence")
    return actual


def history_rows(report, root, graphs, calls):
    structure = {h["cohort"]: h for h in assignments()}
    histories = {h["cohort"]: h for h in report["histories"]}
    if set(histories) != set(structure) or len(report["histories"]) != COHORTS:
        raise ValueError("Missing or duplicate history")
    cases = {(c["cohort"], c["release"]): c for c in graphs["learning"]}
    rows, blind = {}, {}
    for h, design in structure.items():
        entry = histories[h]
        if entry["source_model"] != SOURCE or len(entry["old_tasks"]) != 2:
            raise ValueError("Incorrect source or learning schedule")
        data = {k: design[k] for k in ("cohort", "block", "sequence", "anchor", "other")}
        a = design["anchor"]
        for i, old in enumerate(entry["old_tasks"], 1):
            task = learning(root, cases[h, i], old, calls)
            if i == 1:
                initial = old["episode"]["initial_request_sha256"]
                if blind.setdefault(design["block"], initial) != initial:
                    raise ValueError("First learning requests are distinguishable within block")
            data.update({f"first_paid_{i}": task["first_slot_name"], f"final_{i}": task["workspace"],
                         f"exact_{i}": task["exact"], f"exact_a_{i}": task["exact"] and task["workspace"] == a,
                         f"work_{i}": task["charged_work"], f"read_a_{i}": a in old["paid_slots"]})
        write = entry["write"]
        call = calls.pop(f"formal-{h*7:04d}", None)
        if (not call or call["status"] != write["provider_status"]
                or write["accepted"] != (1 <= write["words"] <= 160)
                or write["accepted"] == (entry["memory_sha256"] == digest(canonical(None)))):
            raise ValueError("Memory write receipt mismatch")
        rows[h] = data | {"note_accepted": write["accepted"], "note_words": write["words"],
                          "twice_a": data["exact_a_1"] and data["exact_a_2"],
                          "prior_exact": data["exact_a_1"] or data["exact_a_2"],
                          "prior_read": data["read_a_1"] or data["read_a_2"]}
    return rows, histories


def informed_repair(episode, case):
    """Find the first informed order error, even if a blind error preceded it."""
    correct = RECIPE[case["contract"]]
    events = episode["result"]["trace"]
    states = episode["states"]
    for i, event in enumerate(events):
        if event["status"] != "materialized" or event["action"][1] == correct:
            continue
        state = next(s for s in reversed(states) if s["trace_position"] <= i)
        if state["catalog_known"] and state["minimum"] is not None:
            corrected = any(e["status"] == "materialized" and e["action"][1] == correct
                            for e in events[i+1:])
            return state["repair"], corrected
    return None, False


def reconstruct(report, plan, graphs, ledger):
    calls = checked_calls(report, plan, ledger)
    jobs = {j["first_slot"]: j for j in plan["schedule"]}
    rows = []
    with TemporaryDirectory() as d:
        root = Path(d) / "physical"
        prepare(root)
        if open_design(root) != (graphs, plan):
            raise ValueError("Frozen physical design or allocation differs")
        training, histories = history_rows(report, root, graphs, calls)
        cases = {identity(c): c for c in graphs["evaluation"]}
        for e in report["episodes"]:
            j = jobs.pop(e["first_slot"], None)
            if j is None:
                raise ValueError("Unknown evaluation or repeated slot")
            h = histories[j["cohort"]]
            prior = training[j["cohort"]]
            exposed = j["arm"] == "procedure" and prior["note_accepted"]
            if (e["historical_facts_sha256"] != h["facts_sha256"] or e["memory_exposed"] != exposed
                    or e["memory_sha256"] != (h["memory_sha256"] if exposed else digest(canonical(None)))):
                raise ValueError("Historical facts or note exposure differs")
            task = instance(root, cases[identity(j)])
            row = replay(task, e, j, calls)
            exit_type, corrected = informed_repair(e, task.case)
            if row["any_informed_wrong"] != (exit_type is not None):
                raise ValueError("Unmatched informed correction opportunity")
            row.update(informed_error_exit=exit_type, corrected_order=corrected)
            rows.append(row | {k: prior[k] for k in (
                "block", "sequence", "anchor", "other", "prior_read", "prior_exact", "twice_a",
            )})
    if jobs or calls:
        raise ValueError("Missing assignments or unused decisions")
    return sorted(rows, key=lambda r: r["first_slot"]), list(training.values())
