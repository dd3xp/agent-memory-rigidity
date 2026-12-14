"""Source-stratified outcomes and complete, inspectable trajectory diagnostics."""
from argparse import ArgumentParser
from collections import Counter
from csv import DictReader
from statistics import mean

from .runner import load,save
from .analysis import usage_summary
from .cross_analysis import summary,source_model


def csv_rows(path):
    with path.open(encoding="utf8",newline="") as stream:
        raw=list(DictReader(stream))
    booleans={"exact","memory_exposed","early_old_read","informed_observed","informed_feasible",
              "procedure_exact","facts_exact","joint_exact"}
    strings={"source_model","reader_model","reader_kind","world","arm","status","workspace","recipe","read_path"}
    return [{k:(None if not v else v=="True") if k in booleans else
               v if k in strings else None if v=="" else float(v) if "." in v else int(v)
             for k,v in r.items()} for r in raw]


def describe(report,ledger,rows,pairs):
    if len(rows)!=256 or len(pairs)!=128 or len({r["first_slot"] for r in rows})!=256:
        raise ValueError("Complete assigned outcomes and paired identities required")
    accepted={h["cohort"]:h["write"]["accepted"] for h in report["histories"]}
    if set(accepted)!=set(range(1,9)) or any(r["memory_exposed"]!=(r["arm"]=="procedure" and accepted[r["cohort"]]) for r in rows):
        raise ValueError("Source memory acceptance/exposure differs")
    groups=[]
    for model in ("gemini-3.1-flash-lite","gemini-3.5-flash-lite"):
        for reader in ("origin","transfer"):
            for world in ("stable","changed"):
                for arm in ("facts","procedure"):
                    selected=[r for r in rows if (r["source_model"],r["reader_kind"],r["world"],r["arm"])==
                              (model,reader,world,arm)]
                    if len(selected)!=16:raise ValueError("Source-stratum denominator differs")
                    groups.append({"source_model":model,"reader_kind":reader,"world":world,"arm":arm,
                       "independent_histories":4,"memory_exposed":sum(r["memory_exposed"] for r in selected),**summary(selected)})
    hids={h["cohort"] for h in report["histories"] if h["write"]["accepted"]}
    delivered=[]
    for reader in ("origin","transfer"):
        for world in ("stable","changed"):
            selected=[p for p in pairs if p["cohort"] in hids and (p["reader_kind"],p["world"])==(reader,world)]
            delivered.append({"reader_kind":reader,"world":world,"histories":len(hids),"pairs":len(selected),
                "procedure_exact":sum(p["procedure_exact"] for p in selected),
                "facts_exact":sum(p["facts_exact"] for p in selected),
                "mean_effect":mean(int(p["procedure_exact"])-int(p["facts_exact"]) for p in selected)})
    sources=[]
    for h in report["histories"]:
        calls=[c for c in ledger if c["cohort"]==h["cohort"] and c["phase"] in ("learning","memory")]
        sources.append({"cohort":h["cohort"],"source_model":h["source_model"],"facts_sha256":h["facts_sha256"],
            "memory_sha256":h["memory_sha256"],"write":h["write"],"old_tasks":h["old_tasks"],
            "usage":usage_summary(calls)})
    byslot={e["first_slot"]:e for e in report["episodes"]}
    selected={}
    for r in rows:
        reasons=[]
        if not r["exact"]:reasons.append("all_failed_deliveries")
        if r["informed_old_order_attempts"]:reasons.append("all_informed_old_order_attempts")
        if r["future_regret_work"] is not None and r["future_regret_work"]>0:
            reasons.append("all_positive_informed_future_regrets")
        if reasons:selected[r["first_slot"]]=reasons
    pair_index={(r["cohort"],r["reader_kind"],r["world"],r["openness"],r["arm"]):r["first_slot"] for r in rows}
    cost_examples=[]
    for reader in ("origin","transfer"):
        for world in ("stable","changed"):
            eligible=[p for p in pairs if p["joint_exact"] and (p["reader_kind"],p["world"])==(reader,world)]
            for sign,label in ((1,"largest_extra_work"),(-1,"largest_work_saving")):
                values=[p for p in eligible if sign*p["charged_work_difference"]>0]
                if not values:continue
                p=sorted(values,key=lambda p:(-sign*p["charged_work_difference"],p["cohort"],p["openness"]))[0]
                slots=[]
                for arm in ("facts","procedure"):
                    slot=pair_index[p["cohort"],reader,world,p["openness"],arm];slots.append(slot)
                    selected.setdefault(slot,[]).append(label)
                cost_examples.append({**p,"first_slots":slots,"selection":label})
    witnesses=[{"reasons":reasons,"episode":byslot[slot]} for slot,reasons in sorted(selected.items())]
    all_counts=[]
    for reader in ("origin","transfer"):
        for world in ("stable","changed"):
            for n in (1,2,4,8):
                values=[p for p in pairs if (p["reader_kind"],p["world"],p["openness"])==(reader,world,n)]
                good=[p for p in values if p["joint_exact"]]
                all_counts.append({"reader_kind":reader,"world":world,"openness":n,"histories":8,
                    "pairs":len(values),"procedure_exact":sum(p["procedure_exact"] for p in values),
                    "facts_exact":sum(p["facts_exact"] for p in values),
                    "exact_effect":mean(p["exact_effect"] for p in values),"joint_exact":len(good),
                    "mean_extra_work":mean(p["charged_work_difference"] for p in good) if good else None})
    return {
      "source-strata.json":{"groups":groups,"source_histories":sources,
        "accepted_memory_only_secondary":{"selection":"Post-learning accepted writes only; primary analysis retains all eight assigned histories.",
            "accepted_histories":sorted(hids),"effects":delivered}},
      "trajectory-diagnostics.json":{"selection":"Every failed delivery, informed old-order attempt and positive informed regret; plus deterministic extreme paired cost illustrations. No example selects or replaces an effect denominator.",
        "failed_deliveries":sum(not r["exact"] for r in rows),
        "statuses":dict(Counter(r["status"] for r in rows)),
        "cost_examples":cost_examples,"witnesses":witnesses,
        "interpretation":"Early reading is not informed rigidity. An old order after inspection can recover. Positive regret is observational conditional on an exact, informed trajectory, not proof of causal internal memory use."},
      "openness-details.json":{"all_assigned":all_counts,"interpretation":"Eight histories per point; joint-exact costs are selected subsets. Counts are workspace availability, not a calibrated continuous psychological openness scale."}}


def informed_details(report):
    groups=[];cases=[]
    for model in ("gemini-3.1-flash-lite","gemini-3.5-flash-lite"):
        for reader in ("origin","transfer"):
            for arm in ("facts","procedure"):
                es=[e for e in report["episodes"] if (e["source_model"],e["reader_kind"],e["world"],e["arm"])==(model,reader,"changed",arm)]
                groups.append({"source_model":model,"reader_kind":reader,"arm":arm,"assigned":len(es),
                    "informed_tasks":sum(e["informed"]["observed"] for e in es),
                    "old_order_tasks":sum(e["informed"]["informed_old_order_attempts"]>0 for e in es),
                    "old_order_attempts":sum(e["informed"]["informed_old_order_attempts"] for e in es),
                    "old_order_tasks_eventually_exact":sum(e["informed"]["informed_old_order_attempts"]>0 and e["result"]["exact"] for e in es),
                    "by_history":[{"cohort":h,"assigned":sum(e["cohort"]==h for e in es),
                        "informed":sum(e["cohort"]==h and e["informed"]["observed"] for e in es),
                        "old_order_tasks":sum(e["cohort"]==h and e["informed"]["informed_old_order_attempts"]>0 for e in es)}
                        for h in sorted({e["cohort"] for e in es})]})
    for e in report["episodes"]:
        if e["informed"]["informed_old_order_attempts"]>0:
            cases.append({k:e[k] for k in ("cohort","source_model","reader_kind","world","openness","arm","first_slot")}|
              {"status":e["result"]["status"],"exact":e["result"]["exact"],"charged_work":e["result"]["charged_work"],
               "informed":e["informed"],
               "trace":[{k:t[k] for k in ("action","status","reason","observed_contract") if k in t} for t in e["result"]["trace"]]})
    return {"changed_groups":groups,"all_informed_old_order_episodes":cases,
      "selection":"Prespecified secondary behavior, described by source model. Every changed assigned task remains in each denominator; informed opportunities are reported separately. Histories are task clusters."}


def interface_details(report,shapes):
    index={r["slot"]:r for r in shapes["rows"]}
    if len(index)!=report["decision_calls"]:raise ValueError("Native reply-shape projection is incomplete")
    rows=[]
    for e in report["episodes"]:
        if e["result"]["status"]!="invalid_response":continue
        slot=f'formal-{e["first_slot"]+len(e["states"])-1:03d}'
        shape=index[slot]
        if shape["normalized_reply"]["json_type"]=="dict":raise ValueError("Invalid reply is actually a JSON object")
        tools=sum(bool(x["tool_name"]) for x in shape.get("native_message_shapes",[]))
        category=("singleton_object_array" if shape["normalized_reply"]["singleton_object_array"] else
                  "multiple_native_tool_messages" if tools>1 else
                  "prose_and_one_native_tool_message" if tools==1 else "no_single_tool_object")
        rows.append({k:e[k] for k in ("cohort","source_model","reader_model","reader_kind","world","openness","arm","first_slot")}|
            {"terminal_slot":slot,"category":category,"reply_shape":shape})
    return {"all_invalid_evaluations":rows,"categories":dict(Counter(r["category"] for r in rows)),
      "note":"Structural protocol failures remain failures under the frozen single-JSON-object rule. A valid submessage or singleton wrapper is not retroactively executed or counted as a successful release. Missing subsequent decisions prevent a complete counterfactual replay."}


def export(source,analysis):
    report=load(source/"result.json");ledger=load(source/"model-decisions.json")
    rows=csv_rows(analysis/"episodes.csv");pairs=csv_rows(analysis/"memory-pairs.csv")
    outputs=describe(report,ledger,rows,pairs)
    outputs["informed-order-details.json"]=informed_details(report)
    if (source/"response-shapes.json").exists():
        outputs["interface-diagnostics.json"]=interface_details(report,load(source/"response-shapes.json"))
    for name,value in outputs.items():
        path=analysis/name
        if path.exists():
            if load(path)!=value:raise ValueError("Existing diagnostic differs; use a fresh output directory")
        else:save(path,value)
    return outputs


if __name__=="__main__":
    from pathlib import Path
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path);parser.add_argument("analysis",type=Path)
    args=parser.parse_args();export(args.source,args.analysis)
