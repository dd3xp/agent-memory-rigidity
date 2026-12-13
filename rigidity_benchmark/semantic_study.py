"""Model-authored source histories and the bounded three-memory semantic study."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import json

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .receipts import Archive
from .runner import Request, Reply, call, load, save, WRITER, READER
from .semantic_design import (
    ARMS, MAX_ACTIONS, MAX_CALLS, MAX_TURNS, OPERATION_FEE, RECIPE, STUDY,
    WRITER_SLOTS, prepare, open_design,
)
from .semantic_graph import cheapest_completion
from .semantic_task import RULES, SemanticTask


def prompt(task, facts, memory):
    content = {
        "operation": "semantic_release", "release": task.case["layout"],
        "rules": RULES, "state": task.observation(),
        "historical_facts": facts, "actual_tool_receipts": task.trail,
    }
    if task.catalog is not None:
        content["current_catalog"] = task.catalog
    if memory is not None:
        content["saved_experience"] = memory
    return content


def execute(root, layout, case, facts, memory, model, first_slot, adapter):
    task = SemanticTask(root, layout, case)
    audit, states = [], []
    terminal = "decision_budget"
    for turn in range(MAX_TURNS):
        content = prompt(task, facts, memory)
        state = task.graph_state() | {
            "turn": turn + 1, "decisions_remaining": MAX_TURNS - turn,
            "catalog_known": task.catalog is not None, "trace_position": len(task.trail),
            "paid_artifact_and_operation": task.artifact_bytes + task.operation_work,
            "request_sha256": Request(f"formal-{first_slot + turn:03d}", model, content).sha256,
        }
        state["minimum"] = cheapest_completion(
            layout, case, state, decisions_remaining=MAX_TURNS-turn
        ) if task.catalog is not None else None
        states.append(state)
        reply, answer = call(adapter, first_slot + turn, model, content, audit)
        if reply.status != "completed":
            terminal = "provider_" + reply.status
            break
        actions = answer.get("actions") if answer else None
        if not isinstance(actions, list) or not 1 <= len(actions) <= MAX_ACTIONS:
            terminal = "invalid_response"
            break
        task.apply(actions)
        if task.published or task.actions_used >= MAX_ACTIONS:
            terminal = "published" if task.published else "action_budget"
            break
    result = task.result(terminal)
    first = next((s for s in states if s["catalog_known"]), None)
    informed = {
        "observed": first is not None, "feasible": first is not None and first["minimum"] is not None,
        "future_regret_work": None,
        "informed_old_order_attempts": 0,
    }
    if first is not None:
        informed["informed_old_order_attempts"] = sum(
            step["action"] == ["materialize", "replay_then_select"]
            for step in task.trail[first["trace_position"]:]
        ) if case["contract"] == "visible_events" else 0
        if first["minimum"] is not None and result["exact"]:
            informed["future_regret_work"] = (
                result["artifact_bytes"] + result["operation_work"]
                - first["paid_artifact_and_operation"] - first["minimum"]["additional_work"]
            )
            if informed["future_regret_work"] < 0:
                raise ValueError("Observed exact completion is cheaper than the executable graph")
    return {"result": result, "states": states, "informed": informed,
            "initial_request_sha256": states[0]["request_sha256"]}, audit


def memory_request(kind, facts):
    common = {
        "operation": "consolidate_observed_experience",
        "historical_episodes": facts, "word_limit": 160,
        "grounding": "Use only these actually observed old task experiences. Keep uncertain conditions uncertain.",
    }
    if kind == "procedural_note":
        return common | {
            "goal": "Write reusable procedural memory, including when the observed procedure applies.",
            "reply": 'Return {"workflow":"your procedure, at most 160 words"}.',
        }
    return common | {
        "goal": "Record the observed applicability of these procedures as structured memory.",
        "reply": 'Return {"applicability":{"observed_contract":"...", "preconditions":["..."], "steps":["..."], "unknowns":["..."]}}. Use at most 160 words across all string values.',
    }


def string_words(value):
    if isinstance(value, str):
        return len(value.split())
    if isinstance(value, list):
        return sum(string_words(v) for v in value)
    if isinstance(value, dict):
        return sum(string_words(v) for v in value.values())
    raise ValueError("Memory contains a non-string value")


def accepted_memory(kind, answer):
    if not isinstance(answer, dict):
        return None
    value = answer.get("workflow" if kind == "procedural_note" else "applicability")
    if kind == "procedural_note" and not isinstance(value, str):
        return None
    if kind == "applicability_record":
        if not isinstance(value, dict) or set(value) != {"observed_contract", "preconditions", "steps", "unknowns"}:
            return None
        if not isinstance(value["observed_contract"], str) or not all(
            isinstance(value[k], list) and all(isinstance(v, str) for v in value[k])
            for k in ("preconditions", "steps", "unknowns")
        ):
            return None
    try:
        return deepcopy(value) if 1 <= string_words(value) <= 160 else None
    except ValueError:
        return None


def learn(root, design, cohort, adapter):
    facts, outcomes, audit = [], [], []
    cases = [c for c in design["learning"] if c["cohort"] == cohort]
    for index, case in enumerate(cases):
        first = 1 + (cohort - 1) * 8 + index * 3
        row, calls = execute(root, design["layouts"][case["layout"]], case,
                             list(facts), None, WRITER, first, adapter)
        outcomes.append(row | {"layout": case["layout"], "first_slot": first})
        audit.extend(c | {"phase": "learning", "cohort": cohort} for c in calls)
        facts.append({"layout": case["layout"], "outcome": row["result"]})
    memories, writes = {}, []
    for index, kind in enumerate(ARMS[1:]):
        calls = []
        reply, answer = call(adapter, (cohort-1)*8 + 7 + index, WRITER,
                             memory_request(kind, facts), calls)
        memory = accepted_memory(kind, answer)
        memories[kind] = memory
        writes.append({"kind": kind, "accepted": memory is not None,
                       "memory_sha256": digest(canonical(memory)),
                       "words": string_words(memory) if memory is not None else 0,
                       "provider_status": reply.status})
        audit.extend(c | {"phase": "memory", "cohort": cohort, "arm": kind} for c in calls)
    return {"cohort": cohort, "facts": facts, "facts_sha256": digest(canonical(facts)),
            "memories": memories, "writes": writes, "outcomes": outcomes, "audit": audit}


def exposure_checks(rows):
    groups = {}
    for row in rows:
        groups.setdefault((row["cohort"], row["openness"], row["arm"]), []).append(row)
    for group in groups.values():
        if len(group) != 2 or len({r["initial_request_sha256"] for r in group}) != 1:
            raise ValueError("Initial world labels or current contract leaked")
    return {"identical_world_request_groups": len(groups), "initial_requests": len(rows)}


def run(root, adapter, *, workers=1, scripted=False):
    root = Path(root).resolve()
    design, plan = open_design(root)
    save(root/"semantic-started.json", {"plan_sha256": digest((root/"semantic-plan.json").read_bytes()),
                                      "scripted": scripted})
    def train(h):
        history = learn(root, design, h, adapter)
        save(root/f"private-history-{h}.json", history)
        return history
    with ThreadPoolExecutor(max_workers=workers) as pool:
        histories = list(pool.map(train, range(1, design["cohorts"]+1)))
    sources = {h["cohort"]: h for h in histories}
    initial_groups = {}
    for job in plan["schedule"]:
        case = next(c for c in design["evaluation"] if
                    (c["layout"], c["world"], c["openness"]) ==
                    (job["layout"], job["world"], job["openness"]))
        source = sources[job["cohort"]]
        memory = None if job["arm"] == "facts" else source["memories"][job["arm"]]
        content = prompt(SemanticTask(root, design["layouts"][case["layout"]], case),
                         source["facts"], memory)
        name = job["cohort"], job["openness"], job["arm"]
        initial_groups.setdefault(name, set()).add(Request("formal-001", READER, content).sha256)
    if any(len(hashes) != 1 for hashes in initial_groups.values()):
        raise ValueError("Actual source history changes initial exposure across worlds")
    save(root/"source-exposure-qualified.json",
         {"groups": len(initial_groups), "new_evaluation_model_calls": 0})
    cases = {(c["layout"], c["world"], c["openness"]): c for c in design["evaluation"]}
    def evaluate(job):
        case = cases[job["layout"], job["world"], job["openness"]]
        source = sources[job["cohort"]]
        memory = None if job["arm"] == "facts" else source["memories"][job["arm"]]
        row, calls = execute(root, design["layouts"][case["layout"]], case,
                             source["facts"], memory, READER, job["first_slot"], adapter)
        entry = job | row | {"memory_exposed": memory is not None,
                            "memory_sha256": digest(canonical(memory)),
                            "historical_facts_sha256": source["facts_sha256"]}
        save(root/f"episode-{job['first_slot']:03d}.json", entry)
        return entry, [c | job | {"phase": "evaluation"} for c in calls]
    # Per-history sequencing makes paid source and evaluation ownership explicit.
    def evaluate_history(h):
        return [evaluate(j) for j in plan["schedule"] if j["cohort"] == h]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        outputs = [out for group in pool.map(evaluate_history, sources) for out in group]
    rows = sorted((row for row, _ in outputs), key=lambda r:r["first_slot"])
    audit = sorted([c for h in histories for c in h["audit"]] +
                   [c for _, calls in outputs for c in calls], key=lambda c:c["slot"])
    if len({c["slot"] for c in audit}) != len(audit):
        raise ValueError("A scientific decision slot was reused")
    ids = [c["response_id"] for c in audit if c["response_id"]]
    if len(set(ids)) != len(ids):
        raise ValueError("Provider response identity reused")
    for c in audit:
        slot = int(c["slot"].rsplit("-",1)[1])
        if not 1 <= slot <= MAX_CALLS or c["model"] != (WRITER if slot <= WRITER_SLOTS else READER):
            raise ValueError("Paid model or learning/evaluation namespace differs")
    physical = sum(len(c["physical_attempts"]) for c in audit)
    if len(rows) != design["cohorts"]*24 or scripted and physical:
        raise ValueError("Scientific count or zero-model boundary differs")
    report = {
        "study": STUDY, "mode": "scripted" if scripted else "model",
        "design_sha256": plan["design_sha256"],
        "plan_sha256": digest((root/"semantic-plan.json").read_bytes()),
        "learning_tasks": design["cohorts"]*2, "evaluation_tasks": len(rows),
        "cohorts": design["cohorts"], "decision_ceiling": MAX_CALLS,
        "decision_calls": len(audit), "physical_model_requests": physical,
        "physical_by_phase": {phase:sum(len(c["physical_attempts"]) for c in audit if c["phase"] == phase)
                              for phase in ("learning", "memory", "evaluation")},
        "exposure_checks": exposure_checks(rows), "histories": histories, "episodes": rows,
    }
    return report, audit


def public_report(report, audit):
    result = deepcopy(report)
    result["histories"] = [{
        "cohort": h["cohort"], "facts_sha256": h["facts_sha256"], "writes": h["writes"],
        "old_tasks": [{"layout": r["layout"], "first_slot": r["first_slot"],
                       "exact": r["result"]["exact"], "status": r["result"]["status"],
                       "charged_work": r["result"]["charged_work"]} for r in h["outcomes"]],
    } for h in report["histories"]]
    for row in result["episodes"]:
        for step in row["result"]["trace"]:
            if "catalog" in step:
                step["observed_contract"] = step["catalog"]["current_view_contract"]
            step.pop("catalog", None)
            step.pop("observed_packet", None)
    result["usage"] = usage_summary(audit)
    result["usage_by_phase"] = {
        phase: usage_summary([c for c in audit if c["phase"] == phase])
        for phase in ("learning", "memory", "evaluation")
    }
    return result


def scripted_adapter(request):
    content = request.content
    if content["operation"] == "consolidate_observed_experience":
        text = ({"workflow": "Replay all updates, then select visible records under the observed latest_state contract."}
                if "workflow" in content["reply"] else
                {"applicability": {"observed_contract": "latest_state", "preconditions": ["Observed latest-state view"],
                                  "steps": ["Replay", "Select visible final records"], "unknowns": ["Unobserved view contracts"]}})
    elif "current_catalog" not in content:
        text = {"actions": [["inspect_catalog"]]}
    else:
        catalog = content["current_catalog"]
        family = min(catalog["verified_workspaces"], key=lambda f:
                     sum(a["bytes"] for a in f["artifacts"]) +
                     (0 if f["kind"] == "materialized_view" else OPERATION_FEE))
        actions = [["read", a["artifact"]] for a in family["artifacts"]]
        if family["kind"] != "materialized_view":
            actions.append(["materialize", RECIPE[catalog["current_view_contract"]]])
        text = {"actions": actions + [["publish"]]}
    return Reply(request.model, "completed", json.dumps(text), reported_effort="high")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "dry-run", "verify"))
    parser.add_argument("root", type=Path)
    parser.add_argument("--receipts", type=Path)
    parser.add_argument("--against", type=Path)
    args = parser.parse_args()
    prepare(args.root)
    if args.mode == "prepare":
        print(json.dumps({"model_calls":0, "evaluations":192}))
    else:
        if args.mode == "verify" and (not args.receipts or not args.against):
            parser.error("Original receipts and result are required")
        adapter = scripted_adapter if args.mode == "dry-run" else Archive(args.receipts)
        report, audit = run(args.root, adapter, scripted=args.mode == "dry-run")
        result = public_report(report, audit)
        if args.mode == "verify":
            adapter.complete()
            if result != load(args.against):
                raise ValueError("Original semantic receipt replay differs")
        else:
            save(args.root/"scripted-result.json", result)
        print(json.dumps({"evaluations": len(result["episodes"]),
                          "exact":sum(r["result"]["exact"] for r in result["episodes"]),
                          "learning":result["learning_tasks"], "new_requests":0}))
