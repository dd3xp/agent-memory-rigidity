"""Replay v14 public edges and recompute both decision gates without private note text."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .competitive_design import instance
from .competitive_episode import completion
from .competitive_scoring import project_calls
from .persistence_design import (
    ARMS, BLOCKS, CALL_CAP, COHORTS, EVALUATIONS, STUDY, open_design, prepare, request, slot,
)
from .persistence_trial import allowed_slots, partial, source
from .post_catalog import eligibility as inspect
from .post_catalog_replay import acquisition, execute_turn, projection as old_projection
from .repair import eligibility as repair
from .repair_scoring import visible
from .semantic_design import MAX_TURNS


def sanitize(row):
    item = deepcopy(row)
    item["result"]["trace"] = list(map(visible, item["result"]["trace"]))
    return item


def projection(report):
    out = old_projection(report | {"episodes": []})
    for h, original in zip(out["histories"], report["histories"], strict=True):
        h.update(block=original["block"], learned=original["learned"])
    for e in report["episodes"]:
        branches = {arm: dict(second=sanitize(b["second"]), finals={k: sanitize(v) for k, v in b["finals"].items()})
                    for arm, b in e["branches"].items()}
        out["episodes"].append(e | dict(prefix=sanitize(e["prefix"]) if e["prefix"] else None, branches=branches))
    return out


def project_ledger(audit):
    return [row | {k: c[k] for k in ("turn", "folder", "block") if k in c}
            for row, c in zip(project_calls(audit), audit, strict=True)]


def play(task, job, row, call, previous, turn, arm=None):
    """Compare the complete resulting state and the newly paid cost of this edge."""
    state = row["state"]
    before = task.graph_state() | dict(slot=slot(job, turn, arm), turn=turn, trace_position=len(task.trail),
                                       catalog_known=task.catalog is not None,
                                       minimum=completion(task, MAX_TURNS-turn+1) if task.catalog else None)
    if (any(state[k] != v for k, v in before.items())
            or any(call[k] != state[k] for k in ("slot", "request_sha256", "content_sha256", "payload_sha256"))):
        raise ValueError("Different pre-decision state")
    stop = execute_turn(task, call, "tool_feedback" in state, row["result"]["trace"])
    if turn == MAX_TURNS and not stop:
        stop = "decision_budget"
    if sanitize(partial(task, state, stop, previous)) != row:
        raise ValueError("State, edge cost or reported delivery differs")
    return stop


def replay(task, job, e, calls, owners, bank):
    if any(e[k] != v for k, v in job.items()):
        raise ValueError("Reassigned menu or order")
    block = job["block"]
    prefix, gate, recovery = e["prefix"], e["inspection"], e["recovery"]
    blind = request(task, job, 1)
    if job["blind_fallback"]:
        owners[block] = calls.pop(blind.slot), gate["source"]
    first, reason = owners[block]
    eligible = reason == "eligible"
    if (gate["source"] != reason or gate["folder"] != job["folder"] or recovery["folder"] != job["folder"]
            or blind.payload_sha256 != first["payload_sha256"]
            or (prefix is not None) != gate["used"] or gate["used"] != (eligible or job["blind_fallback"])):
        raise ValueError("Different blind assignment")
    order, missing = [], []
    if prefix:
        stop = play(task, job, prefix, first, None, 1)
        if inspect(task, stop) != reason:
            raise ValueError("Inspection missing")
        if not stop:
            for arm in job["permutation"] if eligible else ["bare"]:
                target = order if arm == "bare" or bank[block, source(job, arm)] else missing
                target.append(arm)
    if (order != gate["order"] or missing != gate["missing"] or set(order) != set(e["branches"])
            or set(order) != set(gate["payloads"])):
        raise ValueError("Missing or extra offer")
    why = "no_note" if "outdated" in missing else "no_opportunity"
    payloads = {}
    for arm in order:
        task2 = deepcopy(task)
        branch = e["branches"][arm]
        second = branch["second"]
        entry = calls.pop(slot(job, 2, arm))
        if entry["payload_sha256"] != gate["payloads"][arm]:
            raise ValueError("Assigned payload differs")
        terminal = play(task2, job, second, entry, prefix["result"], 2, arm)
        names = [] if terminal else ["withdraw" if arm == "outdated" else arm]
        if arm == "outdated":
            why = repair(task2, [prefix["state"], second["state"]], terminal)
            if why == "eligible" and task2.trail[-2]["status"] != "materialized":
                why = "non_adjacent"
            if why == "eligible":
                names = job["final_pair"]
                pair = recovery["pair"]
                ids = [slot(job, 3, name) for name in names]
                if (pair["order"] != names or pair["slots"] != ids
                        or pair["rejected_order"] != task2.trail[-2]["action"][1]
                        or pair["payloads"] != [calls[k]["payload_sha256"] for k in ids]
                        or len(set(pair["payloads"])) != 2):
                    raise ValueError("Different rejection or assigned pair")
        if set(branch["finals"]) != set(names):
            raise ValueError("Unregistered final branch")
        for name in names:
            call = calls.pop(slot(job, 3, name))
            payloads[name] = call["payload_sha256"]
            play(deepcopy(task2), job, branch["finals"][name], call, second["result"], 3, name)
    if (why != recovery["reason"] or (why == "eligible") != bool(recovery["pair"])
            or payloads != recovery["payloads"]):
        raise ValueError("Different eligibility or schedule")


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
        bank = {}
        for h, history in enumerate(report["histories"], 1):
            cases = [c for c in graphs["learning"] if c["cohort"] == h]
            if history["cohort"] != h or any(history[k] != cases[0][k] for k in ("block", "learned")):
                raise ValueError("Different acquisition order or source rule")
            for old, case in zip(history["old_tasks"], cases, strict=True):
                acquisition(root, case, old, calls)
            memory = calls.pop(f"formal-{7*h:04d}")
            if memory["status"] != history["write"]["provider_status"]:
                raise ValueError("Memory decision mismatch")
            bank[history["block"], history["learned"]] = history["write"]["accepted"]
        held = {c["folder"]: c for c in graphs["evaluation"]}
        blind = {}
        for e, job in zip(report["episodes"], plan["schedule"], strict=True):
            replay(instance(root, held.pop(job["folder"])), job, e, calls, blind, bank)
    if (held or calls or len(blind) != BLOCKS or sum(s == "eligible" for _, s in blind.values()) != report["inspection_blocks"]
            or sum(bool(e["recovery"]["pair"]) for e in report["episodes"]) != report["eligible_pairs"]):
        raise ValueError("Incomplete graph or extra calls")
