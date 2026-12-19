"""Reconstruct visible actions, task outcomes, prices and branch assignment without model calls."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .competitive_design import instance
from .competitive_episode import completion
from .competitive_scoring import project_calls
from .post_catalog import eligibility
from .post_catalog_replay import execute_turn
from .repair import result
from .repair_scoring import visible
from .semantic_design import MAX_TURNS
from .source_design import (
    BLOCKS, CALL_CAP, COHORTS, EVALUATIONS, LINKS_SHA, STUDY, allowed_slots, histories, open_design, prepare, slot,
)


def projection(report):
    out = deepcopy(report)
    for e in out["episodes"]:
        for r in [e["prefix"], *(b["result"] for b in e["continuations"].values())]:
            r["trace"] = list(map(visible, r["trace"]))
    return out


def project_ledger(audit):
    fields = ("block", "current", "folder", "permutation", "turn")
    return [row | {k: c[k] for k in fields} for row, c in zip(project_calls(audit), audit, strict=True)]


def registered_calls(report, plan, ledger):
    calls = {c["slot"]: c for c in ledger}
    owners = allowed_slots(plan)
    if (len(calls) != len(ledger) or len(calls) != report["decision_calls"]
            or sum(len(c["physical_attempts"]) for c in ledger) != report["physical_model_requests"]
            or usage_summary(ledger) != report["usage"]):
        raise ValueError("Different cost or decision count")
    if any(s not in owners or any(c[k] != v for k, v in owners[s].items()) for s, c in calls.items()):
        raise ValueError("Unregistered decision")
    return calls


def check_turn(task, job, state, arm, events, calls, turn):
    key = slot(job, arm, turn)
    call = calls.pop(key)
    before = task.graph_state() | {
        "turn": turn, "slot": key, "trace_position": len(task.trail), "catalog_known": task.catalog is not None,
        "minimum": completion(task, MAX_TURNS-turn+1) if task.catalog else None,
    }
    if (any(state[k] != v for k, v in before.items()) or call["arm"] != arm
            or any(call[k] != v for k, v in job.items())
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
    order = [] if stop else ["bare"]
    if reason == "eligible":
        order = job["permutation"]
        if digest(canonical(expected)) != gate["prefix_sha256"]:
            raise ValueError("Different inspection")
    arms = e["continuations"]
    if (gate["gate"] != reason or gate["order"] != order or set(arms) != set(order)
            or set(gate["payloads"]) != set(order) or gate["state_sha256"] != digest(canonical(task.graph_state()))
            or bool(gate["common_content_sha256"]) != (reason == "eligible")):
        raise ValueError("Inspection gate or branch set differs")
    if len(set(gate["payloads"].values())) != len(order):
        raise ValueError("Treatment exposure mismatch")
    for arm in order:
        if gate["payloads"][arm] != arms[arm]["states"][0]["payload_sha256"]:
            raise ValueError("Uncommitted second decision")
        replay_branch(task, job, arm, arms[arm], calls, prefix)


def reconstruct(report, graphs, plan, ledger):
    if (report["study"] != STUDY or report["plan_sha256"] != digest(canonical(plan)+b"\n")
            or report["design_sha256"] != plan["design_sha256"] or report["evaluation_tasks"] != EVALUATIONS
            or report["cohorts"] != COHORTS or report["blocks"] != BLOCKS
            or report["learning_tasks"] != 0 or report["memory_writes"] != 0
            or report["decision_ceiling"] != CALL_CAP or report["mode"] not in ("model", "scripted")):
        raise ValueError("Unexpected release")
    links = report["source_links"]
    if report["mode"] == "model" and digest(canonical(links)) != LINKS_SHA:
        raise ValueError("Unregistered parent histories")
    for link, h in zip(links, histories(), strict=True):
        if any(h[k] != link[k] for k in ("cohort", "block", "learned")):
            raise ValueError("Unmatched source")
    calls = registered_calls(report, plan, ledger)
    with TemporaryDirectory() as tmp:
        root = Path(tmp)/"witness"
        prepare(root)
        if open_design(root) != (graphs, plan):
            raise ValueError("Design differs from the preregistered grid")
        held = {c["folder"]: c for c in graphs["evaluation"]}
        blind, n = {}, 0
        for e, j in zip(report["episodes"], plan["schedule"], strict=True):
            payload = e["states"][0]["payload_sha256"]
            if blind.setdefault(j["block"], payload) != payload:
                raise ValueError("Blind payloads differ")
            replay(instance(root, held.pop(j["folder"])), e, j, calls)
            n += e["gate"]["gate"] == "eligible"
    checks = {"identical_blind_blocks": len(blind), "five_way_comparisons": n,
              "non_history_differences": 0, "old_sources": len(links)}
    if held or calls or n != report["eligible_states"] or checks != report["exposure_checks"]:
        raise ValueError("Incomplete exposure or unmatched calls")
