"""Acquire one prefix, commit eligibility, then issue isolated fresh continuations."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
from pathlib import Path

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .competitive_design import identity, instance
from .competitive_episode import completion, learn, snapshot
from .competitive_tools import CompetitiveRequest
from .cross_model import invoke, save_same
from .repair_design import (
    CALL_CAP, COHORTS, EVALUATIONS, SOURCE, STUDY, allowed_slots, open_design, prepare,
)
from .semantic_design import MAX_ACTIONS, MAX_TURNS, OPERATION_FEE, RECIPE
from .typed_tools import dispatch


def eligibility(task, states, terminal):
    """No response to a continuation is available here. Apply the same rule in both worlds."""
    if terminal:
        return terminal
    if len(states) != MAX_TURNS - 1:
        raise ValueError("Unexpected decision boundary")
    if task.catalog is None:
        return "blind"
    events = task.trail
    if (not events or events[-1]["action"] != ["publish"]
            or events[-1].get("reason") != "incorrect_release" or events[-1]["status"] != "rejected"):
        return "no_explicit_rejection"
    ops = [(i, e) for i, e in enumerate(events) if e["status"] == "materialized"]
    if len(ops) != 1:
        return "operation_count"
    i, op = ops[0]
    before = next(s for s in reversed(states) if s["trace_position"] <= i)
    if not before["catalog_known"] or before["minimum"] is None:
        return "uninformed_operation"
    if (task.workspace != op["state"]["workspace"] or task.graph_state()["candidate"] != "wrong"
            or op["action"][1] == RECIPE[task.case["contract"]]):
        raise ValueError("Incorrect release without a witnessed wrong-order operation")
    if completion(task, 1) != {"actions": 2, "additional_work": OPERATION_FEE}:
        return "unaffordable"
    return "eligible"


def request(task, history, first_slot, turn, feedback, arm):
    note = history["memory"] if arm == "procedure" else None
    content = snapshot(task, history["facts"], note, feedback, turn, None)
    slot = first_slot + turn + int(arm == "procedure")
    return CompetitiveRequest(f"formal-{slot:04d}", SOURCE, content)


def check_pair(requests, note):
    """Prove the request payloads are identical after extracting the treatment."""
    def unpack(req):
        body = json.loads(req.wire_bytes())
        data = json.loads(body["contents"][0]["parts"][0].pop("text"))
        return body, data

    left, facts = unpack(requests["facts"])
    right, added = unpack(requests["procedure"])
    if (("saved_experience" in added) != (note is not None) or added.pop("saved_experience", None) != note
            or "saved_experience" in facts or left != right or facts != added or facts["decisions_left"] != 1
            or facts["actual_tool_receipts"][-1].get("reason") != "incorrect_release"
            or "current_catalog" not in facts):
        raise ValueError("Unmatched repair requests")
    return digest(canonical(facts))


def decide(task, req, arm, adapter, calls):
    turn = MAX_TURNS - req.content["decisions_left"] + 1
    state = task.graph_state() | {
        "turn": turn, "slot": req.slot, "catalog_known": task.catalog is not None,
        "trace_position": len(task.trail), "minimum": completion(task, MAX_TURNS-turn+1) if task.catalog else None,
        "request_sha256": req.sha256, "content_sha256": req.content_sha256, "payload_sha256": req.payload_sha256,
    }
    _, reply, answer = invoke(adapter, req, calls)
    calls[-1].update(arm=arm)
    if reply.status != "completed" or answer is None:
        return state, "model_" + reply.status if reply.status != "completed" else "invalid_response"
    state["tool_feedback"] = dispatch(task, answer)
    if task.published:
        return state, "published"
    return state, "action_budget" if task.actions_used >= MAX_ACTIONS else None


def result(task, terminal):
    row = task.result(terminal or "decision_budget")
    row.pop("early_old_read")
    return row


def evaluate(task, history, job, adapter, checkpoint):
    states, calls = [], []
    feedback = terminal = None
    first = job["first_slot"]
    for turn in range(MAX_TURNS - 1):
        req = request(task, history, first, turn, feedback, "prefix")
        state, terminal = decide(task, req, "prefix", adapter, calls)
        states.append(state)
        if terminal:
            break
        feedback = state["tool_feedback"]
    gate = eligibility(task, states, terminal)
    arms = [] if terminal else ["facts"]
    if gate == "eligible":
        arms = ["procedure", "facts"] if job["note_first"] else ["facts", "procedure"]
    requests = {arm: request(task, history, first, MAX_TURNS-1, feedback, arm) for arm in arms}
    common = check_pair(requests, history["memory"]) if gate == "eligible" else None
    prefix = result(task, terminal or "awaiting_last_decision")
    locked = {"first_slot": first, "gate": gate, "prefix_sha256": digest(canonical(prefix)),
              "prefix_calls": [s["slot"] for s in states], "order": arms, "common_content_sha256": common,
              "payloads": {a: r.payload_sha256 for a, r in requests.items()}}
    checkpoint(locked)
    continuations = {}
    for arm in arms:
        clone = deepcopy(task)
        state, stop = decide(clone, requests[arm], arm, adapter, calls)
        end = result(clone, stop)
        end["trace"] = end["trace"][len(task.trail):]
        end["additional_work"] = end["charged_work"] - prefix["charged_work"]
        continuations[arm] = {"state": state, "result": end, "final_state": clone.graph_state()}
    if digest(canonical(result(task, terminal or "awaiting_last_decision"))) != locked["prefix_sha256"]:
        raise ValueError("Continuation mutated the shared prefix")
    row = job | {"gate": locked, "states": states, "prefix": prefix, "fork_state": task.graph_state(),
                 "continuations": continuations, "memory_available": history["memory"] is not None,
                 "memory_sha256": history["memory_sha256"], "historical_facts_sha256": history["facts_sha256"]}
    return row, [c | job | {"phase": "evaluation"} for c in calls]


def baseline(row):
    return row["continuations"]["facts"]["result"] if row["continuations"] else row["prefix"]


def run(root, adapter, *, workers=3, scripted=False):
    root = Path(root).resolve()
    design, plan = open_design(root)
    owners = allowed_slots(plan)
    held = {identity(c): c for c in design["evaluation"]}
    plan_sha = digest((root / "cross-plan.json").read_bytes())
    save_same(root / "cross-started.json", {"plan_sha256": plan_sha, "scripted": scripted})

    def acquire(h):
        tasks = [instance(root, c) for c in design["learning"] if c["cohort"] == h]
        history = learn(h, tasks, adapter)
        save_same(root / f"private-history-{h}.json", history)
        return history

    with ThreadPoolExecutor(max_workers=workers) as pool:
        histories = list(pool.map(acquire, range(1, COHORTS + 1)))
    source = {h["cohort"]: h for h in histories}
    initial = {}
    for job in plan["schedule"]:
        h = job["cohort"]
        req = request(instance(root, held[identity(job)]), source[h], job["first_slot"], 0, None, "prefix")
        if initial.setdefault(h, req.payload_sha256) != req.payload_sha256:
            raise ValueError("Visible signal before inspection")
    checks = {"histories": len(initial), "assignments": len(plan["schedule"]), "pre_catalog_differences": 0}
    save_same(root / "source-exposure-qualified.json", checks)

    def evaluate_one(job):
        def commit(locked):
            save_same(root / f'gate-{job["first_slot"]:04d}.json', locked)

        task = instance(root, held[identity(job)])
        entry, calls = evaluate(task, source[job["cohort"]], job, adapter, commit)
        if entry["states"][0]["payload_sha256"] != initial[job["cohort"]]:
            raise ValueError("Exposure mismatch")
        save_same(root / f'episode-{job["first_slot"]:04d}.json', entry)
        return entry, calls

    with ThreadPoolExecutor(max_workers=workers) as pool:
        outputs = list(pool.map(evaluate_one, plan["schedule"]))
    episodes = [entry for entry, _ in outputs]
    calls = [c for h in histories for c in h["audit"]] + [c for _, log in outputs for c in log]
    audit = sorted(calls, key=lambda c: c["slot"])
    ids = [c["response_id"] for c in audit if c["response_id"]]
    if len(set(ids)) != len(ids) or len({c["slot"] for c in audit}) != len(audit):
        raise ValueError("Reused response or decision")
    if any(any(c[k] != v for k, v in owners[c["slot"]].items()) for c in audit):
        raise ValueError("Unregistered decision")
    physical = sum(len(c["physical_attempts"]) for c in audit)
    if len(episodes) != EVALUATIONS or (scripted and physical):
        raise ValueError("Incomplete assignment or paid calls in a scripted run")
    return {
        "study": STUDY, "mode": "scripted" if scripted else "model", "cohorts": COHORTS,
        "plan_sha256": plan_sha, "design_sha256": plan["design_sha256"], "learning_tasks": 2 * COHORTS,
        "memory_writes": COHORTS, "evaluation_tasks": EVALUATIONS, "decision_ceiling": CALL_CAP,
        "decision_calls": len(audit), "physical_model_requests": physical, "exposure_checks": checks,
        "eligible_pairs": sum(e["gate"]["gate"] == "eligible" for e in episodes),
        "histories": histories, "episodes": episodes, "usage": usage_summary(audit),
        "usage_by_phase": {p: usage_summary([c for c in audit if c["phase"] == p])
                           for p in ("learning", "memory", "evaluation")},
    }, audit
