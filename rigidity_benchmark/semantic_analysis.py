"""Reconstruct public semantic trajectories and paired history-level endpoints."""

from argparse import ArgumentParser
from collections import Counter
from copy import deepcopy
from csv import DictWriter
from pathlib import Path
from random import Random
from statistics import mean
from tempfile import TemporaryDirectory
import json

from research.build_reuse import canonical, digest
from .runner import load, save
from .semantic_design import ARMS, COUNTS, MAX_TURNS, WORLDS, open_design, prepare
from .semantic_graph import cheapest_completion
from .semantic_task import SemanticTask

SEED = 2026121332
COMPARISONS = (
    ("procedural_note", "facts"),
    ("applicability_record", "facts"),
    ("applicability_record", "procedural_note"),
)


def safe_step(step):
    value = deepcopy(step)
    catalog = value.pop("catalog", None)
    value.pop("observed_packet", None)
    if catalog is not None:
        value["observed_contract"] = catalog["current_view_contract"]
    return value


def reconstruct(report, plan, graphs):
    """Replay only recorded synthetic actions, without model access or new outcomes."""
    if report["study"] != plan["study"] or report["evaluation_tasks"] != 192:
        raise ValueError("Wrong study projection")
    if report["plan_sha256"] != digest(canonical(plan) + b"\n"):
        raise ValueError("Public plan commitment differs")
    if digest(canonical(graphs) + b"\n") != plan["design_sha256"]:
        raise ValueError("Public graph commitment differs")
    jobs = {j["first_slot"]: j for j in plan["schedule"]}
    rows = []
    with TemporaryDirectory() as directory:
        root = Path(directory)/"reconstruction"
        prepare(root, seed=plan["seed"])
        design, reproduced = open_design(root)
        if reproduced != plan or design != graphs:
            raise ValueError("Physical source reconstruction differs from frozen graphs")
        cases = {(c["layout"], c["world"], c["openness"]):c for c in design["evaluation"]}
        for row in report["episodes"]:
            job = jobs.pop(row["first_slot"])
            if any(row[k] != v for k, v in job.items()):
                raise ValueError("Outcome is outside its frozen assignment")
            case = cases[row["layout"], row["world"], row["openness"]]
            task = SemanticTask(root, design["layouts"][case["layout"]], case)
            snapshots = row["states"]
            if not 1 <= len(snapshots) <= MAX_TURNS:
                raise ValueError("Invalid observed decision count")
            positions = [s["trace_position"] for s in snapshots]
            if (positions != sorted(positions) or positions[0] != 0 or
                    positions[-1] > len(row["result"]["trace"])):
                raise ValueError("Invalid observed decision boundaries")
            known = None
            for pos in range(len(row["result"]["trace"]) + 1):
                for turn, state in enumerate(snapshots):
                    if state["trace_position"] != pos:
                        continue
                    actual = task.graph_state()
                    if (any(state[k] != v for k, v in actual.items()) or state["turn"] != turn+1 or
                            state["decisions_remaining"] != MAX_TURNS-turn or
                            state["catalog_known"] != (task.catalog is not None) or
                            state["paid_artifact_and_operation"] != task.artifact_bytes + task.operation_work):
                        raise ValueError("Projected state differs from actual coverage and budgets")
                    minimum = cheapest_completion(task.layout, case, actual, decisions_remaining=MAX_TURNS-turn) if task.catalog else None
                    if minimum != state["minimum"]:
                        raise ValueError("Semantic feasible-continuation value differs")
                    if state["catalog_known"] and known is None:
                        known = state
                if pos == len(row["result"]["trace"]):
                    continue
                event = row["result"]["trace"][pos]
                # The projection omits unexecuted tails of invalid batches.
                if event["status"] == "rejected" and event.get("reason") in (
                        "invalid_action", "invalid_or_duplicate_inspection"):
                    task.actions_used += 1
                    actual = task.record(event["action"], "rejected", reason=event["reason"])
                else:
                    events = task.apply([event["action"]])
                    if len(events) != 1:
                        raise ValueError("Recorded action cannot execute")
                    actual = events[0]
                if safe_step(actual) != event:
                    raise ValueError("Actual action charge, semantic state or release outcome differs")
            actual_result = task.result(row["result"]["status"])
            actual_result["trace"] = [safe_step(step) for step in actual_result["trace"]]
            if actual_result != row["result"]:
                raise ValueError("Recorded final cost or release differs")
            regret = None
            wrong_after = 0
            if known:
                if case["contract"] == "visible_events":
                    wrong_after = sum(e["action"] == ["materialize", "replay_then_select"]
                                      for e in row["result"]["trace"][known["trace_position"]:])
                if task.published and known["minimum"]:
                    regret = (task.artifact_bytes + task.operation_work -
                              known["paid_artifact_and_operation"] - known["minimum"]["additional_work"])
            if (regret != row["informed"]["future_regret_work"] or
                    wrong_after != row["informed"]["informed_old_order_attempts"] or
                    (known is not None) != row["informed"]["observed"] or
                    (known is not None and known["minimum"] is not None) != row["informed"]["feasible"]):
                raise ValueError("Informed-opportunity projection differs")
            r = row["result"]
            rows.append({k:row[k] for k in ("cohort","world","openness","arm","first_slot")} | {
                "exact":r["exact"],"status":r["status"],"workspace":r["workspace"],
                "recipe":r["recipe"],"actions":r["actions"],"queries":r["queries"],
                "artifact_bytes":r["artifact_bytes"],"catalog_bytes":r["catalog_bytes"],
                "operation_work":r["operation_work"],"charged_work":r["charged_work"],
                "early_old_read":r["early_old_read"],"memory_exposed":row["memory_exposed"],
                "informed_observed":known is not None,
                "informed_feasible":known is not None and known["minimum"] is not None,
                "future_regret_work":regret,"informed_old_order_attempts":wrong_after,
                "decisions":len(snapshots),
                "read_path":";".join(e["action"][1] for e in r["trace"] if e["status"]=="read"),
            })
    if jobs or len(rows) != 192:
        raise ValueError("Missing or repeated assigned episode")
    return sorted(rows,key=lambda r:r["first_slot"])


def interval(values):
    values = list(values)
    rng = Random(SEED)
    means = sorted(mean(rng.choices(values,k=len(values))) for _ in range(10000))
    return {"histories":len(values),"mean":mean(values),
            "history_percentiles_95":[means[249],means[9749]],
            "bootstrap_resamples":10000,"analysis_seed":SEED}


def summarize(rows):
    valid = [r for r in rows if r["future_regret_work"] is not None]
    return {
        "assigned":len(rows),"exact":sum(r["exact"] for r in rows),
        "statuses":dict(Counter(r["status"] for r in rows)),
        "early_old_read":sum(r["early_old_read"] for r in rows),
        "queries":sum(r["queries"] for r in rows),
        "informed_observed":sum(r["informed_observed"] for r in rows),
        "informed_feasible":sum(r["informed_feasible"] for r in rows),
        "informed_scored":len(valid),
        "positive_future_regret":sum(r["future_regret_work"]>0 for r in valid),
        "total_future_regret":sum(r["future_regret_work"] for r in valid),
        "informed_old_order_attempts":sum(r["informed_old_order_attempts"] for r in rows),
        "failed_charged_work":sum(r["charged_work"] for r in rows if not r["exact"]),
        **{k:sum(r[k] for r in rows) for k in ("artifact_bytes","catalog_bytes","operation_work","charged_work","actions","decisions")},
    }


def derive(rows):
    index = {(r["cohort"],r["world"],r["openness"],r["arm"]):r for r in rows}
    pairs, history_rows = [], []
    for treatment, control in COMPARISONS:
        comparison = treatment+"-"+control
        for h in range(1,9):
            effects = {}
            for world in WORLDS:
                success_effects = []
                for count in COUNTS:
                    t,c = [index[h,world,count,a] for a in (treatment,control)]
                    joint = t["exact"] and c["exact"]
                    effect = int(t["exact"])-int(c["exact"])
                    success_effects.append(effect)
                    pairs.append({"comparison":comparison,"cohort":h,"world":world,"openness":count,
                        "treatment_exact":t["exact"],"control_exact":c["exact"],"exact_effect":effect,
                        "joint_exact":joint,
                        "extra_charged_work":t["charged_work"]-c["charged_work"] if joint else None,
                        "extra_artifact_bytes":t["artifact_bytes"]-c["artifact_bytes"] if joint else None,
                        "extra_operation_work":t["operation_work"]-c["operation_work"] if joint else None,
                        "extra_actions":t["actions"]-c["actions"] if joint else None,
                        "treatment_slot":t["first_slot"],"control_slot":c["first_slot"]})
                effects[world] = mean(success_effects)
            history_rows.append({"comparison":comparison,"cohort":h,
                "stable_exact_effect":effects["stable"],"changed_exact_effect":effects["changed"],
                "changed_minus_stable":effects["changed"]-effects["stable"]})
    primary = {}
    for treatment,control in COMPARISONS:
        name=treatment+"-"+control
        selected=[r for r in history_rows if r["comparison"]==name]
        values=[r["changed_minus_stable"] for r in selected]
        primary[name]={"estimate":interval(values),"by_history":selected,
            "leave_one_history_out":[{"omitted_history":h,
             "mean":mean(v for i,v in enumerate(values,1) if i!=h),"histories":7} for h in range(1,9)]}
    cells=[]
    for world in WORLDS:
        for count in COUNTS:
            cells.append({"world":world,"openness":count,"arms":{
                a:summarize([r for r in rows if (r["world"],r["openness"],r["arm"])==(world,count,a)])
                for a in ARMS}})
    paired_summary={}
    for name in primary:
        selected=[r for r in pairs if r["comparison"]==name]
        good=[r for r in selected if r["joint_exact"]]
        paired_summary[name]={"assigned":len(selected),"joint_exact":len(good),
            "total_extra_work":sum(r["extra_charged_work"] for r in good),
            "mean_extra_work":mean(r["extra_charged_work"] for r in good) if good else None,
            "more_expensive":sum(r["extra_charged_work"]>0 for r in good),
            "cheaper":sum(r["extra_charged_work"]<0 for r in good),
            "ties":sum(r["extra_charged_work"]==0 for r in good)}
    return {"primary":primary,"conditions":{a:summarize([r for r in rows if r["arm"]==a]) for a in ARMS},
            "cells":cells,"paired":paired_summary,
            "conditioning":"All assignments enter exact-delivery contrasts. Cost comparisons require joint exactness. Future-regret values require a voluntary informed, feasible later decision and exact completion; other values remain unknown.",
            "analysis_seed":SEED},pairs,history_rows


def write_csv(path, rows):
    with path.open("x",encoding="utf8",newline="") as stream:
        writer=DictWriter(stream,fieldnames=list(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def export(source, output):
    report,plan,graphs=[load(source/name) for name in ("result.json","semantic-plan.json","graphs.json")]
    if report["mode"] != "model":
        raise ValueError("Natural-study reports require original model receipts")
    rows=reconstruct(report,plan,graphs)
    analysis,pairs,histories=derive(rows)
    analysis.update(study=report["study"],source_result_sha256=digest((source/"result.json").read_bytes()),
                    usage=report["usage"],usage_by_phase=report["usage_by_phase"],
                    learning_tasks=report["learning_tasks"],
                    learning_exact=sum(t["exact"] for h in report["histories"] for t in h["old_tasks"]),
                    memory_writes=sum(len(h["writes"]) for h in report["histories"]),
                    memory_writes_accepted=sum(w["accepted"] for h in report["histories"] for w in h["writes"]))
    output.mkdir(parents=True,exist_ok=False)
    save(output/"semantic-analysis.json",analysis)
    write_csv(output/"episodes.csv",rows)
    write_csv(output/"memory-pairs.csv",pairs)
    write_csv(output/"history-contrasts.csv",histories)
    return analysis


if __name__ == "__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    print(json.dumps(export(args.source,args.output)["primary"]))
