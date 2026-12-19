"""Strip private material and reconstruct the prospective gate and the suffix graph offline."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .competitive_design import identity, instance
from .competitive_episode import completion
from .competitive_scoring import public_action
from .cross_analysis import safe_step
from .cross_model import public_report
from .repair import eligibility, result
from .repair_design import EVALUATIONS, STUDY, allowed_slots, open_design, prepare
from .semantic_design import MAX_ACTIONS, MAX_TURNS, RECIPE


def visible(event):
    return safe_step(event) | {"action": public_action(event)}


def projection(report):
    output = public_report(report | {"episodes": []})
    for h, hidden in zip(output["histories"], report["histories"], strict=True):
        for old, observed in zip(h["old_tasks"], hidden["outcomes"], strict=True):
            r = observed["result"]
            old.update(final_order=r["recipe"], workspace=r["workspace"], output_sha256=r["output_sha256"],
                       decisions=len(observed["states"]), trace=list(map(visible, r["trace"])))
    for e in report["episodes"]:
        row = deepcopy(e)
        for r in [row["prefix"], *(v["result"] for v in row["continuations"].values())]:
            r["trace"] = list(map(visible, r["trace"]))
        output["episodes"].append(row)
    return output


def replay_action(task, events):
    if events:
        cmds = [e["action"] for e in events]
        if events[-1].get("reason") == "invalid_batch" and cmds[-1] == ["publish"]:
            cmds.append(["reset"])  # a rejected nonfinal publish has an unexecuted tail
        if list(map(visible, task.apply(cmds))) != events:
            raise ValueError("Different observed actions or costs")


def checked_turn(task, job, state, arm, events, calls, turn):
    key = f'formal-{job["first_slot"] + turn - 1 + int(arm == "procedure"):04d}'
    call = calls.pop(key)
    before = task.graph_state() | {
        "turn": turn, "slot": key, "trace_position": len(task.trail), "catalog_known": task.catalog is not None,
        "minimum": completion(task, MAX_TURNS-turn+1) if task.catalog else None,
    }
    if (any(state[k] != v for k, v in before.items()) or call["arm"] != arm
            or any(call[k] != v for k, v in job.items() if k != "note_first")
            or any(call[k] != state[k] for k in ("request_sha256", "content_sha256", "payload_sha256"))):
        raise ValueError("Wrong branch, request or pre-action state")
    if "tool_feedback" not in state:
        if events:
            raise ValueError("Events without a tool")
        return "invalid_response" if call["status"] == "completed" else "model_" + call["status"]
    if call["status"] != "completed":
        raise ValueError("Dispatch on uncompleted response")
    replay_action(task, events)
    if task.published:
        return "published"
    return "action_budget" if task.actions_used >= MAX_ACTIONS else None


def replay(task, e, job, calls):
    gate, prefix, states = e["gate"], e["prefix"], e["states"]
    if (not 1 <= len(states) <= 2 or any(e[k] != v for k, v in job.items())
            or gate["first_slot"] != job["first_slot"] or gate["prefix_calls"] != [s["slot"] for s in states]):
        raise ValueError("Unmatched schedule")
    trace = prefix["trace"]
    cuts = [s["trace_position"] for s in states] + [len(trace)]
    if cuts[0] or sorted(cuts) != cuts:
        raise ValueError("Bad action boundaries")
    stop = None
    for turn, s in enumerate(states, 1):
        if stop:
            raise ValueError("Prefix past termination")
        stop = checked_turn(task, job, s, "prefix", trace[cuts[turn-1]:cuts[turn]], calls, turn)
    expected = result(task, stop or "awaiting_last_decision")
    if (expected | {"trace": list(map(visible, task.trail))}) != prefix or task.graph_state() != e["fork_state"]:
        raise ValueError("Different prefix state")
    reason = eligibility(task, states, stop)
    order = [] if stop else ["facts"]
    if reason == "eligible":
        order = ["procedure", "facts"] if job["note_first"] else ["facts", "procedure"]
        # Independently witness a legal correction given only the current inputs.
        witness = deepcopy(task)
        old, = (r for r in task.trail if r["status"] == "materialized")
        witness.apply([[old["action"][0], RECIPE[task.case["contract"]]], ["publish"]])
        if not witness.published or result(witness, None)["charged_work"]-prefix["charged_work"] != 256:
            raise ValueError("In-place correction unavailable")
    arms = e["continuations"]
    if (gate["gate"] != reason or gate["order"] != order or set(arms) != set(order)
            or set(gate["payloads"]) != set(order)
            or bool(gate["common_content_sha256"]) != (reason == "eligible")):
        raise ValueError("Rejection gate or branch set differs")
    if len(order) == 2 and (len(set(gate["payloads"].values())) == 2) != e["memory_available"]:
        raise ValueError("Treatment exposure mismatch")
    for arm in order:
        child = deepcopy(task)
        s, end = arms[arm]["state"], arms[arm]["result"]
        if gate["payloads"][arm] != s["payload_sha256"]:
            raise ValueError("Uncommitted continuation")
        terminal = checked_turn(child, job, s, arm, end["trace"], calls, MAX_TURNS)
        observed = result(child, terminal)
        observed.update(trace=list(map(visible, child.trail[len(trace):])),
                        additional_work=observed["charged_work"]-prefix["charged_work"])
        if observed != end or child.graph_state() != arms[arm]["final_state"]:
            raise ValueError("Terminal branch differs")


def reconstruct(report, graphs, plan, ledger):
    if (report["study"] != STUDY or report["plan_sha256"] != digest(canonical(plan)+b"\n")
            or report["design_sha256"] != plan["design_sha256"] or report["evaluation_tasks"] != EVALUATIONS):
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
        if any(c[k] != v for k, v in owners[slot].items()):
            raise ValueError("Wrong registered decision")
    histories = {}
    for h, history in enumerate(report["histories"], 1):
        if history["cohort"] != h:
            raise ValueError("Unexpected history")
        for i, old in enumerate(history["old_tasks"]):
            first = 7 * (h - 1) + 1 + 3 * i
            if first != old["first_slot"] or not 1 <= old["decisions"] <= 3:
                raise ValueError("Invalid acquisition")
            for s in range(first, first + old["decisions"]):
                calls.pop(f"formal-{s:04d}")
        calls.pop(f"formal-{7*h:04d}")
        histories[h] = history
    with TemporaryDirectory() as tmp:
        root = Path(tmp)/"witness"
        prepare(root)
        if open_design(root) != (graphs, plan):
            raise ValueError("Public assignment or data generation differs")
        held = {identity(c): c for c in graphs["evaluation"]}
        initial = {}
        for e, job in zip(report["episodes"], plan["schedule"], strict=True):
            h = job["cohort"]
            history = histories[h]
            payload = e["states"][0]["payload_sha256"]
            if (initial.setdefault(h, payload) != payload or e["memory_sha256"] != history["memory_sha256"]
                    or e["historical_facts_sha256"] != history["facts_sha256"]
                    or e["memory_available"] != history["write"]["accepted"]):
                raise ValueError("Exposures differ from the history")
            replay(instance(root, held.pop(identity(job))), e, job, calls)
    if held or calls or sum(e["gate"]["gate"] == "eligible" for e in report["episodes"]) != report["eligible_pairs"]:
        raise ValueError("Incomplete graph or extra calls")
