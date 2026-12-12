"""Natural reader-only trials with observable, budget-feasible continuation opportunities."""

from argparse import ArgumentParser
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json

from research import build_reuse as build

from . import catalog_study as optional
from .analysis import usage_summary
from .commitment_cost import scripted_adapter
from .count_disclosure import CountTask, public_step
from .opportunity_design import (
    COHORTS, COUNTS, MAGNITUDES, MAX_CALLS, NATURAL, SEED, STUDY, TRAINING_SLOTS, WORLDS,
    key, open_design, prepare, schedule, variant,
)
from .ready_graph import cheapest_completion
from .receipts import Archive
from .runner import MAX_ACTIONS, MAX_TURNS, READER, WRITER, execute_episode, load, save


def exposure_checks(rows):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["cohort"], row["arm"], row["openness"]].append(row)
    expected_groups = {(h, a, k) for h in range(1, COHORTS + 1) for a in ("facts", "solidified") for k in (1, *COUNTS)}
    if set(grouped) != expected_groups:
        raise ValueError("Missing or repeated exposure group")
    for (_, _, count), records in grouped.items():
        conditions = {(r["world"], r["magnitude"]) for r in records}
        expected = {("closed", 0)} if count == 1 else {(w, m) for w in WORLDS for m in MAGNITUDES}
        if (len(records) != len(expected) or conditions != expected
                or len({r["initial_request_sha256"] for r in records}) != 1):
            raise ValueError("First requests disclose more than the route count")
    return {"initial_requests": len(rows), "history_memory_count_groups": len(grouped),
            "world_magnitude_groups": COHORTS * 2 * len(COUNTS)}


def informed_outcome(states, result):
    first = next((state for state in states if state["catalog_known"]), None)
    if first is None:
        return {"catalog_delivered_before_decision": False, "feasible": None, "future_regret_bytes": None}
    minimum = first["optimal_continuation"]
    future = sum(step["read_bytes"] for step in result["trace"][first["trace_position"]:])
    excess = future - minimum["additional_artifact_bytes"] if result["exact"] and minimum is not None else None
    if excess is not None and excess < 0:
        raise ValueError("Observed future reads are cheaper than a feasible graph optimum")
    return {"catalog_delivered_before_decision": True, "feasible": minimum is not None,
            "first_informed_slot": first["slot"], "first_informed_request_sha256": first["request_sha256"],
            "continuation_decision_completed": first["reply_status"] == "completed",
            "actual_future_artifact_bytes": future, "minimum_future_artifact_bytes":
            minimum["additional_artifact_bytes"] if minimum is not None else None,
            "future_regret_bytes": excess}


def evaluate(job, layout, case, packet, source, adapter):
    task = CountTask(layout, case, packet, "count_only")
    note = source["memory"] if job["arm"] == "solidified" else None
    states = []

    def observed(request):
        position = len(states)
        content = request.content
        if request.model != READER or len(content["actual_tool_receipts"]) != len(task.trail):
            raise ValueError("The request is outside the observed reader state")
        if position == 0:
            if ("current_catalog" in content or task.trail or
                    content["state"].get("initial_legal_workspace_count") != job["openness"]):
                raise ValueError("Initial evidence leaked or the route count changed")
        remaining = MAX_TURNS - position
        optimum = None
        if task.catalog is not None:
            optimum = cheapest_completion(layout, case, workspace=task.family, covered=task.components,
                                           actions_remaining=MAX_ACTIONS-task.actions_used,
                                           decisions_remaining=remaining)
        state = {"slot": request.slot, "request_sha256": request.sha256, "turn": position+1,
                 "trace_position": len(task.trail), "workspace": task.family, "coverage": sorted(task.components),
                 "actions_remaining": MAX_ACTIONS-task.actions_used, "decisions_remaining": remaining,
                 "catalog_known": task.catalog is not None, "optimal_continuation": optimum}
        reply = adapter(request)
        state["reply_status"] = reply.status
        states.append(state)
        return reply

    result, audit = execute_episode(task, source["facts"], note, optional.OPTIONAL_RULES,
                                    READER, job["first_slot"], observed)
    if len(states) != len(audit) or any(s["request_sha256"] != c["request_sha256"] for s,c in zip(states,audit,strict=True)):
        raise ValueError("A state projection does not match its model request")
    return job | {"layout": case["layout"], "memory_exposed": note is not None,
                  "historical_facts_sha256": source["facts_sha256"], "catalog_sha256": case["catalog"]["sha256"],
                  "catalog_packet_sha256": packet["sha256"], "initial_request_sha256": states[0]["request_sha256"],
                  "states": states, "informed": informed_outcome(states,result),
                  "result": result | {"decisions": len(audit)}}, [c | job | {"phase":"evaluation"} for c in audit]


def run(root, adapter, *, workers=1, scripted=False):
    root=root.resolve()
    design, plan, source = open_design(root)
    if not scripted and source["mode"] != "model":
        raise ValueError("A model study needs the actual archived learning source")
    save(root/"opportunity-started.json",{"plan_sha256":build.digest((root/"opportunity-plan.json").read_bytes()),"scripted":scripted})
    histories={h["cohort"]:h for h in source["histories"]}
    cases={(c["cohort"],c["world"],c["magnitude"],c["openness"]):c for c in design["evaluation"]}
    def one_history(h):
        outputs=[]
        for job in plan["schedule"]:
            if job["cohort"]!=h:continue
            case=cases[h,job["world"],job["magnitude"],job["openness"]]
            layout=design["layouts"][case["layout"]][variant(case)]
            outputs.append(evaluate(job,layout,case,plan["packets"][key(case)],histories[h],adapter))
        return outputs
    with ThreadPoolExecutor(max_workers=workers) as pool:
        outputs=[entry for group in pool.map(one_history,range(1,COHORTS+1)) for entry in group]
    rows=sorted((r for r,_ in outputs),key=lambda r:r["first_slot"])
    audit=sorted((r for _,calls in outputs for r in calls),key=lambda r:r["slot"])
    ids=[c["response_id"] for c in audit if c["response_id"]]
    if len({c["slot"] for c in audit})!=len(audit) or len(ids)!=len(set(ids)):
        raise ValueError("A decision or original response was reused")
    for c in audit:
        if c["model"]!=READER or not 1<=int(c["slot"].rsplit("-",1)[1])<=MAX_CALLS:
            raise ValueError("An unauthorized model or scientific decision slot was used")
    physical=sum(len(c["physical_attempts"]) for c in audit)
    if len(rows)!=NATURAL or scripted and physical:
        raise ValueError("The evaluation count or zero-model bound differs")
    return {"study":STUDY,"seed":SEED,"mode":"scripted" if scripted else "model","reader":READER,
            "source_author":WRITER,"source_sha256":plan["source_sha256"],"source_checkpoints":plan["source_checkpoints"],
            "source_learning_requests":sum(h["archived_physical_requests"] for h in source["histories"]),
            "new_learning_tasks":0,"cohorts":COHORTS,"evaluation_tasks":len(rows),"nominal_request_cap":MAX_CALLS,
            "decision_calls":len(audit),"physical_model_requests":physical,"physical_by_phase":{"evaluation":physical},
            "design_sha256":plan["design_sha256"],"opportunity_plan_sha256":build.digest((root/"opportunity-plan.json").read_bytes()),
            "exposure_checks":exposure_checks(rows),"rows":rows},audit


def public_report(report,audit):
    return {k:v for k,v in report.items() if k!="rows"} | {
        "episodes":[r|{"result":r["result"]|{"trace":[public_step(s) for s in r["result"]["trace"]]}} for r in report["rows"]],
        "usage":usage_summary(audit),
        "usage_by_arm":{arm:usage_summary([c for c in audit if c["arm"]==arm]) for arm in ("facts","solidified")}}


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=("prepare","dry-run","verify"))
    parser.add_argument("root",type=Path)
    parser.add_argument("--sources",required=True,type=Path)
    parser.add_argument("--receipts",type=Path)
    parser.add_argument("--against",type=Path)
    args=parser.parse_args()
    if args.mode=="verify" and (not args.receipts or not args.against):
        parser.error("Supply original receipts and the published result")
    plan=prepare(args.root,load(args.sources))
    if args.mode=="prepare":
        print(json.dumps({"study":STUDY,"model_calls":0,"tasks":NATURAL}))
        return
    scripted=args.mode=="dry-run"
    adapter=scripted_adapter if scripted else Archive(args.receipts)
    report,audit=run(args.root,adapter,scripted=scripted)
    result=public_report(report,audit)
    if scripted:save(args.root/"scripted-result.json",result)
    else:
        adapter.complete()
        if result!=load(args.against):raise ValueError("Original receipt reconstruction differs")
    print(json.dumps({"mode":report["mode"],"checks":report["exposure_checks"],
                      "exact":sum(r["result"]["exact"] for r in report["rows"]),
                      "original_requests":report["physical_model_requests"],"new_requests":0}))


if __name__=="__main__":
    main()
