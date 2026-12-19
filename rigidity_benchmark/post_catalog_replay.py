"""Rebuild acquisition and every decision boundary of the voluntary catalog trial."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .competitive_design import identity, instance
from .competitive_episode import completion
from .post_catalog import eligibility
from .post_catalog_design import (
    CALL_CAP, COHORTS, EVALUATIONS, STUDY, allowed_slots, open_design, prepare,
)
from .repair import result
from .repair_scoring import projection as strip_private, replay_action, visible
from .semantic_design import MAX_ACTIONS, MAX_TURNS


def projection(report):
    """Keep the old-task tool boundaries too, without disclosing the note or packet contents."""
    out = strip_private(report)
    for public, hidden in zip(out["histories"], report["histories"], strict=True):
        for old, observed in zip(public["old_tasks"], hidden["outcomes"], strict=True):
            states = observed["states"]
            old["turn_ends"] = [s["trace_position"] for s in states[1:]] + [len(old["trace"])]
            old["had_feedback"] = ["tool_feedback" in s for s in states]
    return out


def execute_turn(task, call, had_feedback, events):
    if not had_feedback:
        if events:
            raise ValueError("Actions without a response")
        return "invalid_response" if call["status"] == "completed" else "model_" + call["status"]
    if call["status"] != "completed":
        raise ValueError("Dispatch on uncompleted response")
    replay_action(task, events)
    if task.published:
        return "published"
    return "action_budget" if task.actions_used >= MAX_ACTIONS else None


def acquisition(root, case, old, calls):
    first = (case["cohort"] - 1) * 7 + 1 + MAX_TURNS * (case["release"] - 1)
    n = old["decisions"]
    if (first != old["first_slot"] or not 1 <= n <= MAX_TURNS or len(old["turn_ends"]) != n
            or len(old["had_feedback"]) != n or old["turn_ends"][-1] != len(old["trace"])):
        raise ValueError("Invalid acquisition")
    task = instance(root, case)
    terminal = None
    for i, end in enumerate(old["turn_ends"]):
        if terminal or not len(task.trail) <= end <= len(old["trace"]):
            raise ValueError("Invalid acquisition boundary")
        call = calls.pop(f"formal-{first + i:04d}")
        terminal = execute_turn(task, call, old["had_feedback"][i], old["trace"][len(task.trail):end])
    observed = result(task, terminal)
    if (not terminal and n < MAX_TURNS or observed["recipe"] != old["final_order"]
            or any(observed[k] != old[k] for k in ("exact", "status", "charged_work", "workspace", "output_sha256"))):
        raise ValueError("Different learning outcome")


def check_turn(task, job, state, arm, events, calls, turn):
    offset = 0 if turn == 1 else 2 * turn - 3 + int(arm == "procedure")
    key = f'formal-{job["first_slot"] + offset:04d}'
    call = calls.pop(key)
    before = task.graph_state() | {
        "turn": turn, "slot": key, "trace_position": len(task.trail), "catalog_known": task.catalog is not None,
        "minimum": completion(task, MAX_TURNS-turn+1) if task.catalog else None,
    }
    if (any(state[k] != v for k, v in before.items()) or call["arm"] != arm
            or any(call[k] != v for k, v in job.items() if k != "note_first")
            or any(call[k] != state[k] for k in ("request_sha256", "content_sha256", "payload_sha256"))):
        raise ValueError("Wrong branch, request or pre-action state")
    return execute_turn(task, call, "tool_feedback" in state, events)


def replay_branch(task, job, arm, branch, calls, prefix):
    child = deepcopy(task)
    states, end = branch["states"], branch["result"]
    events = end["trace"]
    start = len(task.trail)
    cut = branch["second_end"] - start
    if len(states) not in (1, 2) or not 0 <= cut <= len(events):
        raise ValueError("Invalid continuation boundary")
    stop = check_turn(child, job, states[0], arm, events[:cut], calls, 2)
    if (child.published != branch["immediate"] or bool(stop) != (len(states) == 1)
            or stop and cut != len(events)):
        raise ValueError("Incorrect immediate publication or terminal flag")
    if not stop:
        stop = check_turn(child, job, states[1], arm, events[cut:], calls, 3)
    observed = result(child, stop)
    observed.update(trace=list(map(visible, child.trail[start:])),
                    additional_work=observed["charged_work"]-prefix["charged_work"])
    if observed != end or child.graph_state() != branch["final_state"]:
        raise ValueError("Terminal branch differs")


def replay(task, e, job, calls):
    gate, prefix, states = e["gate"], e["prefix"], e["states"]
    if (len(states) != 1 or any(e[k] != v for k, v in job.items())
            or gate["first_slot"] != job["first_slot"] or gate["prefix_calls"] != [states[0]["slot"]]):
        raise ValueError("Unmatched schedule")
    stop = check_turn(task, job, states[0], "prefix", prefix["trace"], calls, 1)
    expected = result(task, stop or "awaiting_second_decision")
    if (expected | {"trace": list(map(visible, task.trail))}) != prefix or task.graph_state() != e["fork_state"]:
        raise ValueError("Different prefix state")
    reason = eligibility(task, stop)
    order = [] if stop else ["facts"]
    if reason == "eligible":
        order = ["procedure", "facts"] if job["note_first"] else ["facts", "procedure"]
        if digest(canonical(expected)) != gate["prefix_sha256"]:
            raise ValueError("Different inspection")
    arms = e["continuations"]
    if (gate["gate"] != reason or gate["order"] != order or set(arms) != set(order)
            or set(gate["payloads"]) != set(order) or gate["state_sha256"] != digest(canonical(task.graph_state()))
            or bool(gate["common_content_sha256"]) != (reason == "eligible")):
        raise ValueError("Inspection gate or branch set differs")
    if len(order) == 2 and (len(set(gate["payloads"].values())) == 2) != e["memory_available"]:
        raise ValueError("Treatment exposure mismatch")
    for arm in order:
        if gate["payloads"][arm] != arms[arm]["states"][0]["payload_sha256"]:
            raise ValueError("Uncommitted second decision")
        replay_branch(task, job, arm, arms[arm], calls, prefix)


def reconstruct(report, graphs, plan, ledger):
    if (report["study"] != STUDY or report["plan_sha256"] != digest(canonical(plan)+b"\n")
            or report["design_sha256"] != plan["design_sha256"] or report["evaluation_tasks"] != EVALUATIONS
            or report["cohorts"] != len(report["histories"]) or len(report["histories"]) != COHORTS
            or report["learning_tasks"] != 2 * COHORTS or report["memory_writes"] != COHORTS
            or report["decision_ceiling"] != CALL_CAP):
        raise ValueError("Unexpected study")
    calls = {c["slot"]: c for c in ledger}
    owners = allowed_slots(plan)
    if (len(calls) != len(ledger) or len(calls) != report["decision_calls"]
            or sum(len(c["physical_attempts"]) for c in ledger) != report["physical_model_requests"]
            or usage_summary(ledger) != report["usage"] or any(
                usage_summary([c for c in ledger if c["phase"] == p]) != report["usage_by_phase"][p]
                for p in ("learning", "memory", "evaluation"))):
        raise ValueError("Cost or call count mismatch")
    for slot, c in calls.items():
        if slot not in owners or any(c[k] != v for k, v in owners[slot].items()):
            raise ValueError("Wrong registered decision")
    with TemporaryDirectory() as tmp:
        root = Path(tmp)/"witness"
        prepare(root)
        if open_design(root) != (graphs, plan):
            raise ValueError("Public assignment or data generation differs")
        for h, history in enumerate(report["histories"], 1):
            if history["cohort"] != h:
                raise ValueError("Unexpected history")
            cases = [c for c in graphs["learning"] if c["cohort"] == h]
            for old, case in zip(history["old_tasks"], cases, strict=True):
                acquisition(root, case, old, calls)
            memory = calls.pop(f"formal-{7*h:04d}")
            if memory["status"] != history["write"]["provider_status"]:
                raise ValueError("Memory decision mismatch")
        held = {identity(c): c for c in graphs["evaluation"]}
        initial = {}
        for e, job in zip(report["episodes"], plan["schedule"], strict=True):
            h = job["cohort"]
            history = report["histories"][h-1]
            payload = e["states"][0]["payload_sha256"]
            if (initial.setdefault(h, payload) != payload or e["memory_sha256"] != history["memory_sha256"]
                    or e["historical_facts_sha256"] != history["facts_sha256"]
                    or e["memory_available"] != history["write"]["accepted"]):
                raise ValueError("Exposures differ from the history")
            replay(instance(root, held.pop(identity(job))), e, job, calls)
    if held or calls or sum(e["gate"]["gate"] == "eligible" for e in report["episodes"]) != report["eligible_pairs"]:
        raise ValueError("Incomplete graph or extra calls")
