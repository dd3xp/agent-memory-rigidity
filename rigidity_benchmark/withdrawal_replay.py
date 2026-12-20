"""Reconstruct v17 task states and policy totals from the public action projection."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .competitive_design import instance
from .competitive_episode import completion
from .persistence_replay import sanitize
from .persistence_trial import partial
from .post_catalog import eligibility
from .post_catalog_replay import acquisition, execute_turn
from .semantic_design import MAX_TURNS
from .withdrawal_design import (
    BLOCKS, CALL_CAP, EVALUATIONS, REPAIRS, STUDY, open_design, prepare, request, slot,
)
from .withdrawal_policy import summarize
from .withdrawal_trial import allowed_slots, matched


def play(task, job, edge, call, previous, turn, arm):
    state = edge["state"]
    before = task.graph_state() | dict(slot=slot(job, turn, arm), turn=turn, trace_position=len(task.trail),
                                       catalog_known=task.catalog is not None,
                                       minimum=completion(task, MAX_TURNS-turn+1) if task.catalog else None)
    if (any(state[k] != v for k, v in before.items())
            or any(call[k] != state[k] for k in ("slot", "request_sha256", "content_sha256", "payload_sha256"))):
        raise ValueError("Inconsistent state or request")
    stop = execute_turn(task, call, "tool_feedback" in state, edge["result"]["trace"])
    if turn == MAX_TURNS and not stop:
        stop = "decision_budget"
    if sanitize(partial(task, state, stop, previous)) != edge:
        raise ValueError("Different action, cost or delivery")
    return stop


def replay(task, job, episode, calls, blind, note_written):
    b = job["block"]
    prefix, gate, last = (episode[k] for k in ("prefix", "inspection", "recovery"))
    opening = request(task, job, 1, "prefix")
    # A single response was applied to every matched graph in the block. Its observed
    # actions must agree. Status and observations after those actions can differ.
    commands = [event["action"] for event in prefix["result"]["trace"]]
    if b not in blind:
        blind[b] = calls.pop(opening.slot), commands
    first, original = blind[b]
    common = prefix["state"]
    n = min(len(original), len(commands))
    if len(commands) > len(original):
        blind[b] = first, commands
    if (original[:n] != commands[:n] or opening.payload_sha256 != first["payload_sha256"]
            or gate["folder"] != job["folder"] or last["folder"] != job["folder"]):
        raise ValueError("Different blind assignment")
    stop = play(task, job, prefix, first, None, 1, "prefix")
    reason = eligibility(task, stop)
    expected = ("offered" if note_written else "no_note") if reason == "eligible" else reason
    order = [] if stop else job["exposure_order"] if expected == "offered" else ["bare"]
    branches = episode["branches"]
    if (gate["reason"] != expected or gate["order"] != order or set(branches) != set(order)
            or set(gate["payloads"]) != set(order) or set(last["parents"]) != set(order)):
        raise ValueError("Different note offer")
    if reason == "eligible":
        bare = request(task, job, 2, "bare", feedback=common.get("tool_feedback"))
        if (gate["prefix_sha256"] != digest(canonical(partial(task, common, None)))
                or matched({"bare": bare}, None) != gate["shared_sha256"]
                or gate["payloads"]["bare"] != bare.payload_sha256
                or len(set(gate["payloads"].values())) != len(order)):
            raise ValueError("Unmatched inspection or current data")
    payloads = {}
    for name in order:
        branch = branches[name]
        before = deepcopy(task)
        second = branch["second"]
        call = calls.pop(slot(job, 2, name))
        if gate["payloads"][name] != call["payload_sha256"]:
            raise ValueError("Second decision differs")
        stop = play(before, job, second, call, prefix["result"], 2, name)
        arms = () if stop else REPAIRS if name == "note" else ("bare",)
        if set(branch["finals"]) != set(arms):
            raise ValueError("Missing or post-terminal continuation")
        for arm in arms:
            final = calls.pop(slot(job, 3, arm))
            payloads[arm] = final["payload_sha256"]
            play(deepcopy(before), job, branch["finals"][arm], final, second["result"], 3, arm)
    if (last["order"] != [k for k in job["final_order"] if k in payloads]
            or payloads != last["payloads"] or bool(last["shared_sha256"]) != ("keep" in payloads)
            or "keep" in payloads and payloads["keep"] == payloads["withdraw"]):
        raise ValueError("Continuation payloads or order differ")


def reconstruct(report, graphs, plan, ledger):
    """Recompute actions and checks observable without the note. Private hashes are commitments only."""
    calls = {c["slot"]: c for c in ledger}
    owners = allowed_slots(plan)
    if (report["study"] != STUDY or report["plan_sha256"] != digest(canonical(plan)+b"\n")
            or report["design_sha256"] != plan["design_sha256"] or report["evaluation_tasks"] != EVALUATIONS
            or report["blocks"] != BLOCKS or report["cohorts"] != BLOCKS or len(report["histories"]) != BLOCKS
            or report["learning_tasks"] != 2*BLOCKS or report["memory_writes"] != BLOCKS
            or report["decision_ceiling"] != CALL_CAP):
        raise ValueError("Unexpected study")
    if (len(calls) != len(ledger) or len(calls) != report["decision_calls"]
            or sum(len(c["physical_attempts"]) for c in ledger) != report["physical_model_requests"]
            or usage_summary(ledger) != report["usage"] or any(
                usage_summary([c for c in ledger if c["phase"] == p]) != report["usage_by_phase"][p]
                for p in ("learning", "memory", "evaluation"))):
        raise ValueError("Cost or call count mismatch")
    for key, c in calls.items():
        if key not in owners or any(c[k] != v for k, v in owners[key].items()):
            raise ValueError("Unregistered decision")
    with TemporaryDirectory() as tmp:
        root = Path(tmp)/"worlds"
        prepare(root)
        if open_design(root) != (graphs, plan):
            raise ValueError("Different assignments or inputs")
        bank = {}
        for h, history in enumerate(report["histories"], 1):
            cases = [c for c in graphs["learning"] if c["cohort"] == h]
            if history["cohort"] != h or any(history[k] != cases[0][k] for k in ("block", "learned")):
                raise ValueError("Different learning order or source rule")
            for old, case in zip(history["old_tasks"], cases, strict=True):
                acquisition(root, case, old, calls)
            write = history["write"]
            memory = calls.pop(f"formal-{7*h:04d}")
            if (memory["status"] != write["provider_status"]
                    or write["accepted"] != (memory["status"] == "completed" and 1 <= write["words"] <= 160)):
                raise ValueError("Different note availability")
            bank[h] = write["accepted"]
        held = {c["folder"]: c for c in graphs["evaluation"]}
        blind = {}
        for e, job in zip(report["episodes"], plan["schedule"], strict=True):
            replay(instance(root, held.pop(job["folder"])), job, e, calls, blind, bank[job["block"]])
    rows, stats = summarize(report["episodes"])
    inspected = {r["block"] for r in rows if r["exposure"] in ("offered", "no_note")}
    if (held or calls or len(blind) != BLOCKS or len(inspected) != report["inspection_blocks"]
            or sum(r["paired"] for r in rows) != report["eligible_pairs"]):
        raise ValueError("Incomplete assignments or unexpected decisions")
    return rows, stats
