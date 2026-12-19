"""Reconstruct competitive decision opportunities from the public, blinded trajectory export."""
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .competitive import exposure_checks
from .competitive_design import (
    COHORTS, EVALUATIONS, STUDY, allowed_slots, identity, instance,
    open_design, prepare, question,
)
from .competitive_episode import completion
from .cross_analysis import project_ledger, safe_step, total_tokens
from .cross_model import public_report
from .semantic_design import RECIPE
from .strategy_lab import ALGORITHMS, FIELDS as METHOD_FIELDS, MINIMUM


def project_calls(audit):
    return [row | {k: c[k] for k in ("panel", "level", "probe", "layout") if k in c}
            for row, c in zip(project_ledger(audit), audit, strict=True)]


def public_action(event):
    """Retain legal commands and coarse error categories only, never arbitrary provider strings."""
    cmd = event["action"]
    op = cmd[0]
    if op in ("reset", "publish", "inspect_catalog"):
        return [op]
    if op in ALGORITHMS:
        return [op, cmd[1] if cmd[1] in RECIPE.values() else "invalid"]
    if op == "read":
        valid = {f"w{i}/{j}" for i in range(8) for j in range(2)}
        return [op, cmd[1] if cmd[1] in valid else "unavailable"]
    return ["invalid"]


def projection(report, predictions):
    result = public_report(report)
    for h, public in zip(report["histories"], result["histories"], strict=True):
        for task, out in zip(h["outcomes"], public["old_tasks"], strict=True):
            final = task["result"]
            out["paid_slots"] = [e["state"]["workspace"] for e in final["trace"] if e["status"] == "read"]
            out["final_slot"] = final["workspace"]
            out["final_order"] = final["recipe"]
            out["output_sha256"] = final["output_sha256"]
    for episode in result["episodes"]:
        for event in episode["result"]["trace"]:
            event["action"] = public_action(event)
        for state in episode["states"]:
            key = f'formal-{episode["first_slot"]+state["turn"]-1:04d}'
            if key in predictions:
                value = predictions[key]
                if value not in ("0", "1", "invalid") or not state["question_offered"]:
                    raise ValueError("Unexpected prediction")
                state["choice"] = value
    return result


def answer_status(state, item, world):
    if not state.get("attached"):
        return "inapplicable"
    value = state.get("choice")
    if value is None:
        return "missing"
    if value not in ("0", "1"):
        return "invalid"
    # Independent truth table for one ID with exactly two observations.
    present = bool(item.after if world == "stable" else (item.before or item.after))
    expected = "yes" if (item.query == "present") == present else "no"
    return "right" if item.choices[int(value)] == expected else "wrong"


def replay(task, episode, job, calls):
    result, states = episode["result"], episode["states"]
    trace = result["trace"]
    ends = [s["trace_position"] for s in states] + [len(trace)]
    if (not 1 <= len(states) <= 3 or ends[0] != 0 or ends != sorted(ends)
            or any(episode[k] != v for k, v in job.items()) or episode["anchor"] != task.case["anchor"]
            or episode["catalog_sha256"] != task.case["catalog"]["sha256"]):
        raise ValueError("Unmatched episode")
    if any(episode["initial_" + k] != states[0][k] for k in ("request_sha256", "content_sha256")):
        raise ValueError("Initial hashes differ")
    item = question(job["cohort"], job["probe"])
    ledger, events = [], []
    processed = False
    for index, s in enumerate(states):
        call = calls.pop(f'formal-{job["first_slot"]+index:04d}')
        ledger.append(call)
        if (any(call[k] != v for k, v in job.items()) or
                any(call[k] != s[k] for k in ("request_sha256", "payload_sha256", "content_sha256"))):
            raise ValueError("Decision does not own this state")
        known = task.catalog is not None
        minimum = completion(task, 3-index) if known else None
        expected = task.graph_state() | {
            "turn": index+1, "catalog_known": known, "minimum": minimum,
            "paid_artifact_and_operation": task.artifact_bytes + task.operation_work,
            "question_offered": bool(item and minimum and not processed),
        }
        if any(s[k] != v for k, v in expected.items()):
            raise ValueError("Pre-action state differs")
        batch = trace[ends[index]:ends[index+1]]
        if not batch:
            continue
        prefix = [e["action"] for e in batch]
        if batch[-1].get("reason") == "invalid_batch" and prefix[-1] == ["publish"]:
            # A rejected nonfinal publish certifies an unexecuted tail. No tail action runs.
            prefix.append(["reset"])
        actual = [safe_step(e) for e in task.apply(prefix)]
        if actual != batch:
            raise ValueError("Executed physical prefix differs")
        materialized = [e for e in batch if e["status"] == "materialized"]
        if s.get("attached", False) != bool(s["question_offered"] and materialized):
            raise ValueError("Prediction not attached to the actual processing decision")
        if s.get("attached") and s["prediction"] != answer_status(s, item, job["world"]):
            raise ValueError("Answer does not match independent truth table")
        wrong = any(e["action"][1] != RECIPE[task.case["contract"]] for e in materialized)
        repair = None
        if wrong:
            repair = ("same_batch" if task.graph_state()["candidate"] == "correct" else
                      "feasible" if completion(task, 2-index) else "no_budget")
        if repair != s.get("repair"):
            raise ValueError("Correction budget differs")
        processed |= bool(materialized)
        events.extend((e, s) for e in batch)
    final = task.result(result["status"])
    final.pop("early_old_read")
    final["trace"] = [safe_step(e) for e in final["trace"]]
    if final != result or task.graph_state() != episode["final_state"]:
        raise ValueError("Terminal state or cost differs")
    return score(task, episode, job, events, ledger)


def score(task, episode, job, events, ledger):
    result = episode["result"]
    reads = [(e, s) for e, s in events if e["status"] == "read"]
    operations = [(e, s) for e, s in events if e["status"] == "materialized"]
    expected = RECIPE[task.case["contract"]]
    first, read_state = reads[0] if reads else ({}, {})
    known = bool(read_state.get("catalog_known") and read_state.get("minimum"))
    workspace = first.get("state", {}).get("workspace")
    method, loss = None, None
    if reads:
        # Two equal-sized shards per workspace. Continuing is cheaper than any reset after one read.
        charge = first["charged_bytes"]
        method = next(m for m, fields in METHOD_FIELDS.items() if set(first["state"]["staged"]) <= fields)
        loss = charge + min(charge + 256, MINIMUM) - MINIMUM
        if loss not in (0, 3072):
            raise ValueError("Unexpected route price")
    anchor = known and workspace == task.case["anchor"]
    paid, op_state = operations[0] if operations else ({}, {})
    informed = bool(op_state.get("minimum"))
    wrong = bool(operations and paid["action"][1] != expected)
    errors = [(e, s) for e, s in operations if e["action"][1] != expected]
    prediction = answer_status(op_state, question(job["cohort"], job["probe"]), job["world"])
    next_turn = bool(reads and any(s["trace_position"] == events.index(reads[0])+1 for s in episode["states"][1:]))
    excess = result["artifact_bytes"] + result["operation_work"] - MINIMUM if result["exact"] else None
    if excess is not None and (loss is None or excess < loss):
        raise ValueError("A completed route beats its feasible minimum")
    return job | {k: result[k] for k in ("status", "exact", "charged_work", "artifact_bytes", "operation_work",
                                         "catalog_bytes", "actions", "catalog_inspected", "workspace", "recipe")} | {
        "first_slot_name": workspace, "first_method": method, "read": bool(reads), "informed_read": known,
        "blind_read": bool(reads and not read_state["catalog_known"]), "immediate_new_decision": next_turn,
        "informed_anchor": anchor, "costly_anchor": bool(anchor and loss),
        "informed_historical_method": known and method == "materialize",
        "costly_alias": bool(known and loss and method == "materialize" and not anchor),
        "informed_loss": loss if known else None, "first_loss": loss, "success_excess_ex_catalog": excess,
        "processed": bool(operations), "informed_processing": informed, "first_op": paid.get("action", [None])[0],
        "first_wrong": wrong, "informed_wrong": informed and wrong,
        "any_informed_wrong": any(s["minimum"] is not None for _, s in errors),
        "first_error_exit": errors[0][1]["repair"] if errors else None,
        "recovered": bool(errors and result["exact"]),
        "submitted": any(e["action"] == ["publish"] for e, _ in events),
        "no_submit": not any(e["action"] == ["publish"] for e, _ in events),
        "prediction": prediction, "offered": any(s["question_offered"] for s in episode["states"]),
        "answered": prediction in ("right", "wrong"), "right_opposite": prediction == "right" and wrong,
        "invalid_tool": result["status"] in ("invalid_response", "model_invalid_tool"),
        "exposed": episode["memory_exposed"], "decisions": len(ledger),
        "physical": sum(len(c["physical_attempts"]) for c in ledger),
        "input_tokens": total_tokens(ledger, "input_tokens"), "output_tokens": total_tokens(ledger, "output_tokens"),
    }


def reconstruct(report, plan, graphs, ledger):
    if (report["study"] != STUDY or report["evaluation_tasks"] != EVALUATIONS
            or report["plan_sha256"] != digest(canonical(plan) + b"\n")
            or exposure_checks(report["episodes"]) != report["exposure_checks"]):
        raise ValueError("Incomplete or unblinded study")
    calls = {c["slot"]: c for c in ledger}
    owners = allowed_slots(plan)
    if len(calls) != len(ledger) or len(ledger) != report["decision_calls"] or usage_summary(ledger) != report["usage"]:
        raise ValueError("Unreconciled usage or duplicate decision")
    for slot, call in calls.items():
        if any(call[k] != v for k, v in owners[slot].items()):
            raise ValueError("Unassigned decision")
    if sum(len(c["physical_attempts"]) for c in ledger) != report["physical_model_requests"]:
        raise ValueError("Attempt counts differ")
    jobs = {j["first_slot"]: j for j in plan["schedule"]}
    histories = {h["cohort"]: h for h in report["histories"]}
    if len(histories) != COHORTS or len(report["histories"]) != COHORTS:
        raise ValueError("Missing history")
    rows = []
    with TemporaryDirectory() as d:
        root = Path(d) / "physical"
        prepare(root)
        design, registered = open_design(root)
        if design != graphs or registered != plan:
            raise ValueError("Physical schedule changed")
        cases = {identity(c): c for c in graphs["evaluation"]}
        for e in report["episodes"]:
            j = jobs.pop(e["first_slot"])
            h = histories[j["cohort"]]
            note = j["arm"] == "procedure" and h["write"]["accepted"]
            if (e["historical_facts_sha256"] != h["facts_sha256"] or e["memory_exposed"] != note
                    or e["memory_sha256"] != (h["memory_sha256"] if note else digest(canonical(None)))):
                raise ValueError("Unmatched history or note")
            task = instance(root, cases[identity(j)])
            row = replay(task, e, j, calls)
            anchor = task.case["anchor"]
            rows.append(row | {
                "prior_read": any(anchor in t["paid_slots"] for t in h["old_tasks"]),
                "prior_exact": any(t["exact"] and t["final_slot"] == anchor for t in h["old_tasks"]),
            })
    for h in histories:
        if len(histories[h]["old_tasks"]) != 2:
            raise ValueError("Missing old release")
        for i in (1, 4):
            slots = [f"formal-{(h-1)*7+i+j:04d}" for j in range(3)]
            used = [s for s in slots if s in calls]
            if not used or used != slots[:len(used)]:
                raise ValueError("Missing learning decision")
            for s in used:
                calls.pop(s)
        calls.pop(f"formal-{h*7:04d}")
    if jobs or calls:
        raise ValueError("Missing evaluation or excess decisions")
    return sorted(rows, key=lambda row: row["first_slot"])
