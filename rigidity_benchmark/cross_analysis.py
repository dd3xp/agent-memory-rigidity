"""Independent public action reconstruction and history-cluster contrasts."""
from argparse import ArgumentParser
from collections import Counter
from copy import deepcopy
from csv import DictWriter
from pathlib import Path
from random import Random
from statistics import mean
from tempfile import TemporaryDirectory

from research.build_reuse import canonical,digest
from .runner import load,save
from .analysis import usage_summary
from .cross_model import prepare,open_design,source_model,allowed_slots,exposure_checks
from .semantic_task import SemanticTask
from .semantic_graph import cheapest_completion

SEED=2026121402
FIELDS=("input_tokens","output_tokens","reasoning_tokens")
ENDPOINTS=("origin_stable","origin_changed","transfer_stable","transfer_changed",
           "stable_transfer_gap","changed_transfer_gap","changed_minus_stable_transfer_gap")


def safe_step(step):
    value=deepcopy(step)
    catalog=value.pop("catalog",None)
    value.pop("observed_packet",None)
    if catalog is not None:value["observed_contract"]=catalog["current_view_contract"]
    return value


def project_ledger(audit):
    fields=("slot","model","status","reported_effort","request_sha256","payload_sha256","content_sha256",
            "phase","cohort","world","openness","arm","reader_kind","reader_model","source_model","first_slot")
    return [{k:deepcopy(c[k]) for k in fields if k in c}|{"physical_attempts":deepcopy(c["physical_attempts"])} for c in audit]


def total_tokens(calls,key):
    values=[a["usage"].get(key) for c in calls for a in c["physical_attempts"]]
    return sum(values) if all(type(v) is int and v>=0 for v in values) else None


def reconstruct(report,plan,graphs,ledger):
    if report["mode"]!="model" or report["evaluation_tasks"]!=256 or report["cohorts"]!=8:
        raise ValueError("Not a complete natural cross-model report")
    if report["plan_sha256"]!=digest(canonical(plan)+b"\n") or plan["design_sha256"]!=digest(canonical(graphs)+b"\n"):
        raise ValueError("Public design/assignment commitment differs")
    if exposure_checks(report["episodes"])!=report["exposure_checks"]:
        raise ValueError("Canonical reader/world exposure differs")
    calls={c["slot"]:c for c in ledger};reserved=allowed_slots(plan)
    if len(calls)!=len(ledger):raise ValueError("Paid decision counted twice")
    for c in ledger:
        if c["slot"] not in reserved or any(c[k]!=v for k,v in reserved[c["slot"]].items()):
            raise ValueError("Native model/phase ownership differs")
    if len(ledger)!=report["decision_calls"] or usage_summary(ledger)!=report["usage"]:
        raise ValueError("Original usage projection differs")
    phases={p:usage_summary([c for c in ledger if c["phase"]==p]) for p in ("learning","memory","evaluation")}
    if phases!=report["usage_by_phase"]:raise ValueError("Phase costs differ")
    jobs={j["first_slot"]:j for j in plan["schedule"]}
    rows=[];seen=set()
    with TemporaryDirectory() as directory:
        root=Path(directory)/"physical";prepare(root,seed=plan["seed"],study=plan["study"])
        design,reproduced=open_design(root)
        if plan!=reproduced or graphs!=design:raise ValueError("Deterministic physical data differs")
        cases={(c["layout"],c["world"],c["openness"]):c for c in design["evaluation"]}
        for row in report["episodes"]:
            job=jobs.pop(row["first_slot"])
            if any(row[k]!=v for k,v in job.items()):raise ValueError("Outcome assignment changed")
            case=cases[row["layout"],row["world"],row["openness"]]
            task=SemanticTask(root,design["layouts"][case["layout"]],case)
            snapshots=row["states"];positions=[v["trace_position"] for v in snapshots]
            if not 1<=len(snapshots)<=3 or positions[0]!=0 or positions!=sorted(positions) or positions[-1]>len(row["result"]["trace"]):
                raise ValueError("Invalid observed decision boundaries")
            if (row["initial_request_sha256"]!=snapshots[0]["request_sha256"] or
                    row["initial_content_sha256"]!=snapshots[0]["content_sha256"]):
                raise ValueError("Initial request/content projection differs")
            task_calls=[];known=None
            for pos in range(len(row["result"]["trace"])+1):
                for turn,state in enumerate(snapshots):
                    if state["trace_position"]!=pos:continue
                    actual=task.graph_state()
                    if (any(state[k]!=v for k,v in actual.items()) or state["turn"]!=turn+1 or
                            state["decisions_remaining"]!=3-turn or state["catalog_known"]!=(task.catalog is not None) or
                            state["paid_artifact_and_operation"]!=task.artifact_bytes+task.operation_work):
                        raise ValueError("Observed semantic state or budget differs")
                    minimum=cheapest_completion(task.layout,case,actual,decisions_remaining=3-turn) if task.catalog else None
                    if minimum!=state["minimum"]:raise ValueError("Feasible semantic continuation differs")
                    if state["catalog_known"] and known is None:known=state
                    slot=f'formal-{row["first_slot"]+turn:03d}'
                    call=calls[slot]
                    if slot in seen or any(call[k]!=state[k] for k in ("request_sha256","payload_sha256","content_sha256")):
                        raise ValueError("Original paid request identity differs")
                    if any(call[k]!=row[k] for k in ("cohort","world","openness","arm","reader_kind","reader_model","source_model","first_slot")):
                        raise ValueError("Paid reader has another assignment")
                    task_calls.append(call);seen.add(slot)
                if pos==len(row["result"]["trace"]):continue
                event=row["result"]["trace"][pos]
                if event["status"]=="rejected" and event.get("reason") in ("invalid_action","invalid_or_duplicate_inspection"):
                    task.actions_used+=1
                    actual=task.record(event["action"],"rejected",reason=event["reason"])
                else:
                    steps=task.apply([event["action"]])
                    if len(steps)!=1:raise ValueError("Recorded action cannot execute")
                    actual=steps[0]
                if safe_step(actual)!=event:raise ValueError("Actual action/price/outcome differs")
            final=task.result(row["result"]["status"])
            final["trace"]=[safe_step(t) for t in final["trace"]]
            if final!=row["result"]:raise ValueError("Final artifact/cost/outcome differs")
            regret=None;old=0
            if known:
                if case["contract"]=="visible_events":
                    old=sum(t["action"]==["materialize","replay_then_select"] for t in final["trace"][known["trace_position"]:])
                if final["exact"] and known["minimum"]:
                    regret=final["artifact_bytes"]+final["operation_work"]-known["paid_artifact_and_operation"]-known["minimum"]["additional_work"]
            check={"observed":known is not None,"feasible":known is not None and known["minimum"] is not None,
                   "future_regret_work":regret,"informed_old_order_attempts":old}
            if check!=row["informed"]:raise ValueError("Projected informed opportunity differs")
            rows.append({k:row[k] for k in ("cohort","source_model","reader_model","reader_kind","world","openness","arm","first_slot")}|
                {k:final[k] for k in ("exact","status","workspace","recipe","actions","queries","artifact_bytes","catalog_bytes","operation_work","charged_work","early_old_read")}|
                {"memory_exposed":row["memory_exposed"],"decisions":len(snapshots),
                 "informed_observed":known is not None,"informed_feasible":check["feasible"],
                 "future_regret_work":regret,"informed_old_order_attempts":old,
                 "invalid_tool_decisions":sum(s.get("tool_feedback",{}).get("status") not in (None,"dispatched") for s in snapshots),
                 "ignored_extra_actions":sum(s.get("tool_feedback",{}).get("unexecuted_extra_actions",0) for s in snapshots),
                 "read_path":";".join(t["action"][1] for t in final["trace"] if t["status"]=="read"),
                 **{key:total_tokens(task_calls,key) for key in FIELDS}})
    if jobs or len(rows)!=256 or seen!={c["slot"] for c in ledger if c["phase"]=="evaluation"}:
        raise ValueError("Missing evaluation or paid outcome")
    return sorted(rows,key=lambda r:r["first_slot"])


def weighted(values):
    groups=[[v for v,h in values if source_model(h)==m] for m in ("gemini-3.1-flash-lite","gemini-3.5-flash-lite")]
    if any(not g for g in groups):raise ValueError("Source-model stratum absent")
    return mean(mean(g) for g in groups)


def interval(history_rows,key):
    groups=[[r for r in history_rows if r["source_model"]==m] for m in ("gemini-3.1-flash-lite","gemini-3.5-flash-lite")]
    rng=Random(SEED)
    sampled=sorted(mean(mean(r[key] for r in rng.choices(g,k=len(g))) for g in groups) for _ in range(10000))
    return {"histories":len(history_rows),"mean":weighted([(r[key],r["cohort"]) for r in history_rows]),
            "source_stratified_history_bootstrap_95":[sampled[249],sampled[9749]],
            "bootstrap_resamples":10000,"analysis_seed":SEED,
            "leave_one_history_out":[{"omitted":h,"mean":weighted([(r[key],r["cohort"]) for r in history_rows if r["cohort"]!=h])} for h in range(1,9)]}


def summary(rows):
    scored=[r for r in rows if r["future_regret_work"] is not None]
    return {"assigned":len(rows),"exact":sum(r["exact"] for r in rows),"statuses":dict(Counter(r["status"] for r in rows)),
        "early_old_read":sum(r["early_old_read"] for r in rows),
        "queries":sum(r["queries"] for r in rows),"invalid_tool_decisions":sum(r["invalid_tool_decisions"] for r in rows),
        "ignored_extra_actions":sum(r["ignored_extra_actions"] for r in rows),
        "informed_observed":sum(r["informed_observed"] for r in rows),"informed_scored":len(scored),
        "positive_future_regret":sum(r["future_regret_work"]>0 for r in scored),
        "total_future_regret":sum(r["future_regret_work"] for r in scored),
        "informed_old_order_attempts":sum(r["informed_old_order_attempts"] for r in rows),
        "failed_charged_work":sum(r["charged_work"] for r in rows if not r["exact"]),
        **{k:sum(r[k] for r in rows) for k in ("charged_work","artifact_bytes","catalog_bytes","operation_work","actions","decisions")}}


def derive(rows):
    idx={(r["cohort"],r["reader_kind"],r["world"],r["openness"],r["arm"]):r for r in rows}
    pairs=[];histories=[]
    for h in range(1,9):
        hr={"cohort":h,"source_model":source_model(h)}
        for reader in ("origin","transfer"):
            for world in ("stable","changed"):
                effects=[]
                for n in (1,2,4,8):
                    t,c=[idx[h,reader,world,n,a] for a in ("procedure","facts")]
                    effect=int(t["exact"])-int(c["exact"]);effects.append(effect);joint=t["exact"] and c["exact"]
                    pairs.append({"cohort":h,"source_model":source_model(h),"reader_kind":reader,"reader_model":t["reader_model"],
                      "world":world,"openness":n,"procedure_exact":t["exact"],"facts_exact":c["exact"],
                      "exact_effect":effect,"joint_exact":joint,"charged_work_difference":t["charged_work"]-c["charged_work"] if joint else None,
                      **{key+"_difference":t[key]-c[key] if joint and t[key] is not None and c[key] is not None else None for key in FIELDS}})
                hr[reader+"_"+world]=mean(effects)
        for world in ("stable","changed"):hr[world+"_transfer_gap"]=hr["transfer_"+world]-hr["origin_"+world]
        hr["changed_minus_stable_transfer_gap"]=hr["changed_transfer_gap"]-hr["stable_transfer_gap"]
        histories.append(hr)
    primary={k:interval(histories,k) for k in ENDPOINTS}
    cells=[{"reader_kind":r,"world":w,"openness":n,"arms":{a:summary([x for x in rows if
              (x["reader_kind"],x["world"],x["openness"],x["arm"])==(r,w,n,a)]) for a in ("facts","procedure")}}
             for r in ("origin","transfer") for w in ("stable","changed") for n in (1,2,4,8)]
    cost_summary=[]
    for reader in ("origin","transfer"):
        for world in ("stable","changed"):
            p=[r for r in pairs if r["reader_kind"]==reader and r["world"]==world]
            good=[r for r in p if r["joint_exact"]]
            cost_summary.append({"reader_kind":reader,"world":world,"assigned":len(p),"joint_exact":len(good),
              "mean_extra_work":mean(r["charged_work_difference"] for r in good) if good else None,
              "total_extra_work":sum(r["charged_work_difference"] for r in good),
              "costlier":sum(r["charged_work_difference"]>0 for r in good),
              "cheaper":sum(r["charged_work_difference"]<0 for r in good),
              "tied":sum(r["charged_work_difference"]==0 for r in good)})
    conditions=[{"reader_kind":r,"arm":a,**summary([x for x in rows if x["reader_kind"]==r and x["arm"]==a])}
                for r in ("origin","transfer") for a in ("facts","procedure")]
    return {"primary":primary,"conditions":conditions,"cells":cells,"paired_costs":cost_summary,
       "histories":8,"source_strata":2,"pattern_components":{
         "origin_stable_memory_effect":primary["origin_stable"]["mean"],
         "transfer_changed_memory_effect":primary["transfer_changed"]["mean"],
         "descriptive_original_benefit_and_transfer_harm":primary["origin_stable"]["mean"]>0 and primary["transfer_changed"]["mean"]<0},
       "interpretation":"All assigned outcomes enter exact effects. Cost comparisons require jointly exact releases. Informed continuations are selected observational subsets, not causal memory effects. Eight source histories are independent units; tasks from one history are correlated."},pairs,histories


def write_csv(path,rows):
    with path.open("x",encoding="utf8",newline="") as f:
        writer=DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        writer.writeheader();writer.writerows(rows)


def export(source,output):
    report=load(source/"result.json");plan=load(source/"cross-plan.json")
    ledger=load(source/"model-decisions.json");graphs=load(source/"graphs.json")
    rows=reconstruct(report,plan,graphs,ledger)
    analysis,pairs,histories=derive(rows)
    analysis.update(study=report["study"],source_result_sha256=digest((source/"result.json").read_bytes()),
      usage=report["usage"],usage_by_phase=report["usage_by_phase"],
      learning_exact=sum(t["exact"] for h in report["histories"] for t in h["old_tasks"]),
      accepted_memory_writes=sum(h["write"]["accepted"] for h in report["histories"]),
      usage_by_reader_and_arm={r:{a:usage_summary([c for c in ledger if c["phase"]=="evaluation" and c["reader_kind"]==r and c["arm"]==a])
                                  for a in ("facts","procedure")} for r in ("origin","transfer")},
      operator_format_repair_events=sum(bool(p.get("operator_transport_format_repair")) for c in ledger for p in c["physical_attempts"]),
      physical_attempt_statuses=dict(Counter(p["status"] for c in ledger for p in c["physical_attempts"])),
      failed_task_usage=usage_summary([c for c in ledger if c["phase"]=="evaluation" and
          not next(e for e in report["episodes"] if e["first_slot"]==c["first_slot"])["result"]["exact"]]))
    output.mkdir(parents=True,exist_ok=False)
    save(output/"cross-analysis.json",analysis)
    write_csv(output/"episodes.csv",rows);write_csv(output/"memory-pairs.csv",pairs);write_csv(output/"history-contrasts.csv",histories)
    return analysis


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__);parser.add_argument("source",type=Path);parser.add_argument("output",type=Path)
    args=parser.parse_args();result=export(args.source,args.output)
    import json
    print(json.dumps(result["primary"]["changed_minus_stable_transfer_gap"]))
