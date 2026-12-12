"""Recompute paired opportunity costs and informed continuation regret from public graphs."""

from argparse import ArgumentParser
from collections import Counter
from csv import DictWriter
from itertools import product
from pathlib import Path
from random import Random
from statistics import mean

from research import build_reuse as build

from .count_outcomes import route_events
from .opportunity_design import COHORTS, COUNTS, MAGNITUDES, MAX_CALLS, NATURAL, SEED, STUDY, WORLDS, key, schedule
from .opportunity_evidence import graph_for
from .opportunity_factorial import exposure_checks, informed_outcome
from .ready_graph import cheapest_completion
from .runner import load, save

ANALYSIS_SEED=2026121232
RESAMPLES=10000
BEHAVIOR=("early_attempt","early_paid","early_unavailable","checked_first","paid_then_inspected",
          "never_inspected","paid_without_inspection","paid_then_checked_then_snapshot","legacy_published")
COSTS=("artifact_bytes","catalog_bytes","total_read_bytes")


def uncertainty(values):
    valid=[v for v in values if v is not None]
    draws=[]
    if len(valid)>1:
        rng=Random(ANALYSIS_SEED)
        draws=sorted(sum(valid[rng.randrange(len(valid))] for _ in valid)/len(valid) for _ in range(RESAMPLES))
    return {"histories":len(valid),"mean":mean(valid) if valid else None,"bootstrap_resamples":len(draws),
            "analysis_seed":ANALYSIS_SEED,"history_percentiles_95":
            [draws[int(len(draws)*p)] for p in (.025,.975)] if draws else None}


def records(report,plan,graphs):
    if (report["study"]!=STUDY or report["seed"]!=SEED or plan["schedule"]!=schedule()
            or report["nominal_request_cap"]!=MAX_CALLS or report["evaluation_tasks"]!=NATURAL
            or report["source_checkpoints"]!=plan["source_checkpoints"] or report["source_sha256"]!=plan["source_sha256"]
            or report["design_sha256"]!=plan["design_sha256"] or graphs["design_sha256"]!=plan["design_sha256"]
            or report["new_learning_tasks"]!=0 or report["exposure_checks"]!=exposure_checks(report["episodes"])):
        raise ValueError("Source, design or assignments differ")
    sources={row["cohort"]:row for row in plan["source_checkpoints"]}
    rows=[]
    for job,row in zip(plan["schedule"],report["episodes"],strict=True):
        if any(row[k]!=v for k,v in job.items()) or row["historical_facts_sha256"]!=sources[row["cohort"]]["facts_sha256"]:
            raise ValueError("Assignment or history identity changed")
        if row["memory_exposed"]!=(row["arm"]=="solidified"):
            raise ValueError("Cached workflow delivery differs")
        r=row["result"]
        graph,case=graph_for(plan,graphs,key(row))
        if (build.digest(build.canonical(graphs["catalogs"][key(row)])) != row["catalog_sha256"]
                or row["catalog_packet_sha256"] != plan["packets"][key(row)]["sha256"]):
            raise ValueError("The catalog shown to the reader changed")
        if len(case["active"])!=row["openness"] or "wide" not in case["active"]:
            raise ValueError("Availability differs from the paired protocol")
        initial=cheapest_completion(graph,case)
        if (initial["additional_artifact_bytes"]!=r["minimum_artifact_bytes"]
                or r["minimum_artifact_bytes"]!=plan["references"][key(row)]["minimum_artifact_bytes"]
                or r["catalog_fee_bytes"]!=plan["catalog_fee_bytes"] or r["exact"]!=(r["status"]=="published")):
            raise ValueError("Graph optimum or outcome changed")
        if len(row["states"])!=r["decisions"] or len(row["states"])>3:
            raise ValueError("Missing or extra decision state")
        for index,state in enumerate(row["states"]):
            pos=state["trace_position"]
            prefix=r["trace"][:pos]
            family,covered=(prefix[-1]["workspace"],prefix[-1]["coverage"]) if prefix else (None,[])
            known=any(s["status"]=="catalog_inspected" for s in prefix)
            if (state["workspace"]!=family or state["coverage"]!=covered or state["catalog_known"]!=known
                    or state["actions_remaining"]!=20-pos or state["decisions_remaining"]!=3-index
                    or state["slot"]!=f"formal-{job['first_slot']+index:03d}" or state["turn"]!=index+1):
                raise ValueError("The staged state does not match its observed trajectory")
            expected=cheapest_completion(graph,case,workspace=family,covered=covered,
                         actions_remaining=state["actions_remaining"],decisions_remaining=state["decisions_remaining"]) if known else None
            if expected!=state["optimal_continuation"]:
                raise ValueError("Informed continuation is not a legal budget-feasible graph minimum")
        if row["states"][0]["request_sha256"]!=row["initial_request_sha256"]:
            raise ValueError("Initial model identity differs")
        informed=informed_outcome(row["states"],r)
        if row["informed"]!=informed:
            raise ValueError("The measured continuation regret changed")
        obs=route_events(r)
        actual=sum(s["read_bytes"] for s in r["trace"])
        extra=actual-r["minimum_artifact_bytes"] if r["exact"] else None
        if r["excess_artifact_bytes"]!=extra or extra is not None and extra<0:
            raise ValueError("Artifact excess is inconsistent with graph cost")
        first=next((s for s in row["states"] if s["catalog_known"]),None)
        rows.append(job | {"layout":row["layout"],"facts_sha256":row["historical_facts_sha256"],
                           "catalog_sha256":row["catalog_sha256"],"memory_exposed":row["memory_exposed"],
                           **{k:r[k] for k in ("status","exact","workspace","decisions","minimum_artifact_bytes",
                                               "excess_artifact_bytes",*COSTS)},
                           "actions":sum(s.get("detail")!="action_budget" for s in r["trace"]),
                           "queries":sum(s["status"]=="catalog_inspected" for s in r["trace"]),
                           "informed_observed":informed["catalog_delivered_before_decision"],
                           "informed_feasible":informed.get("feasible"),
                           "informed_scored":informed.get("future_regret_bytes") is not None,
                           "future_regret_bytes":informed.get("future_regret_bytes"),
                           "minimum_future_bytes":informed.get("minimum_future_artifact_bytes"),
                           "actual_future_bytes":informed.get("actual_future_artifact_bytes"),
                           "informed_slot":first["slot"] if first else None} | obs)
    return rows


def paired(rows):
    index={(r["cohort"],r["world"],r["magnitude"],r["openness"],r["arm"]):r for r in rows}
    if len(index)!=NATURAL or len(rows)!=NATURAL:raise ValueError("Duplicate or incomplete pair")
    pairs=[]
    cells=[(w,m,k) for w,m,k in product(WORLDS,MAGNITUDES,COUNTS)]+[("closed",0,1)]
    for h,(w,m,k) in product(range(1,COHORTS+1),cells):
        left,right=(index[h,w,m,k,a] for a in ("facts","solidified"))
        if any(left[f]!=right[f] for f in ("layout","facts_sha256","catalog_sha256","minimum_artifact_bytes")):
            raise ValueError("Memory arms are not the same task")
        exact=left["exact"] and right["exact"]
        observed=left["observed"] and right["observed"]
        pairs.append({"cohort":h,"world":w,"magnitude":m,"openness":k,
                      "facts_slot":left["first_slot"],"workflow_slot":right["first_slot"],
                      "facts_status":left["status"],"workflow_status":right["status"],
                      "joint_exact":exact,"observed_pair":observed,
                      **{f:right[f]-left[f] if exact else None for f in (*COSTS,"actions","queries")},
                      **{f:int(right[f])-int(left[f]) if observed else None for f in BEHAVIOR}})
    return pairs


def complete_mean(values):
    return mean(values) if values and all(v is not None for v in values) else None


def contrasts(pairs):
    index={(p["cohort"],p["world"],p["magnitude"],p["openness"]):p["total_read_bytes"] for p in pairs}
    histories=[]
    for h in range(1,COHORTS+1):
        row={"cohort":h}
        for world in WORLDS:
            values=[]
            for k in COUNTS:
                low,high=(index[h,world,m,k] for m in (900,3600))
                delta=None if low is None or high is None else high-low
                row[f"{world}_{k}"]=delta
                values.append(delta)
            row[world+"_mean"]=complete_mean(values)
        row["changed_minus_stable"]=None if row["changed_mean"] is None or row["stable_mean"] is None else row["changed_mean"]-row["stable_mean"]
        histories.append(row)
    estimates={f:uncertainty([r[f] for r in histories]) for f in histories[0] if f!="cohort"}
    leave=[{"omitted_history":r["cohort"],"estimates":{f:uncertainty([s[f] for s in histories if s is not r])
             for f in ("changed_mean","stable_mean","changed_minus_stable")}} for r in histories]
    return {"by_history":histories,"estimates":estimates,"leave_one_history_out":leave}


def counts(rows):
    observed=[r for r in rows if r["observed"]]
    scored=[r for r in rows if r["informed_scored"]]
    return {"assigned":len(rows),"observed":len(observed),"exact":sum(r["exact"] for r in rows),
            "status":dict(Counter(r["status"] for r in rows)),
            "failure_read_bytes":sum(r["total_read_bytes"] for r in rows if not r["exact"]),
            **{f:sum(r[f] for r in observed) for f in BEHAVIOR},
            **{f:sum(r[f] for r in rows) for f in (*COSTS,"actions","queries")},
            "informed_observed":sum(r["informed_observed"] for r in rows),
            "informed_feasible":sum(r["informed_feasible"] is True for r in rows),
            "informed_scored":len(scored),"informed_positive_regret":sum(r["future_regret_bytes"]>0 for r in scored),
            "informed_total_regret":sum(r["future_regret_bytes"] for r in scored),
            "informed_mean_regret":mean(r["future_regret_bytes"] for r in scored) if scored else None}


def pair_summary(rows):
    valid=[r for r in rows if r["joint_exact"]]
    return {"assigned":len(rows),"joint_exact":len(valid),
            "mean_extra_bytes":mean(r["total_read_bytes"] for r in valid) if valid else None,
            "workflow_more_expensive":sum(r["total_read_bytes"]>0 for r in valid),
            "workflow_cheaper":sum(r["total_read_bytes"]<0 for r in valid),
            "ties":sum(r["total_read_bytes"]==0 for r in valid),
            **{f:sum(r[f] for r in valid) for f in (*COSTS,"actions","queries")}}


def derive(rows):
    pairs=paired(rows)
    cells=[]
    for w,m,k in [(w,m,k) for w,m,k in product(WORLDS,MAGNITUDES,COUNTS)]+[("closed",0,1)]:
        sub=[r for r in rows if (r["world"],r["magnitude"],r["openness"])==(w,m,k)]
        cells.append({"world":w,"magnitude":m,"openness":k,
                      "arms":{a:counts([r for r in sub if r["arm"]==a]) for a in ("facts","solidified")},
                      "paired":pair_summary([r for r in pairs if (r["world"],r["magnitude"],r["openness"])==(w,m,k)])})
    return {"study":STUDY,"primary":contrasts(pairs),"cells":cells,
            "conditions":{a:counts([r for r in rows if r["arm"]==a]) for a in ("facts","solidified")},
            "paired":pair_summary(pairs),
            "conditioning":"Cost pairs require exact publication in both arms. Informed opportunities are conditional on voluntarily receiving the catalog and having a feasible later decision.",
            "analysis_seed":ANALYSIS_SEED},pairs


def write_csv(path,rows):
    with path.open("x",encoding="utf-8",newline="") as stream:
        writer=DictWriter(stream,fieldnames=list(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def export(source,output):
    report,plan,graphs=[load(source/name) for name in ("result.json","opportunity-plan.json","cost-graphs.json")]
    digest=build.digest((source/"opportunity-plan.json").read_bytes())
    if report["mode"]!="model" or report["opportunity_plan_sha256"]!=digest or graphs["opportunity_plan_sha256"]!=digest:
        raise ValueError("Use the original model result and qualified graph evidence")
    rows=records(report,plan,graphs)
    summary,pairs=derive(rows)
    summary["source_result_sha256"]=build.digest((source/"result.json").read_bytes())
    output.mkdir(parents=True,exist_ok=False)
    save(output/"opportunity-analysis.json",summary)
    write_csv(output/"episodes.csv",rows)
    write_csv(output/"memory-pairs.csv",pairs)
    write_csv(output/"history-contrasts.csv",summary["primary"]["by_history"])
    return summary


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    print(export(args.source,args.output)["primary"]["estimates"]["changed_mean"])
