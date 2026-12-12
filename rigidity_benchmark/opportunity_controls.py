"""Zero-model graph controls and post hoc direction of informed continuation mistakes."""

from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from research import build_reuse as build

from .commitment_cost import OLD_PACK
from .opportunity_design import key
from .opportunity_evidence import graph_for
from .ready_graph import cheapest_completion
from .runner import load,save


def path_cost(layout,case,path,workspace,covered,actions_remaining):
    family=workspace
    have=set(covered)
    cost=0
    if len(path)>actions_remaining:raise ValueError("Control path exceeds the action budget")
    for i,action in enumerate(path):
        if action==["reset"]:
            family,have=None,set()
        elif action==["publish"]:
            if i!=len(path)-1 or have!=set(build.PARTS):raise ValueError("Control path cannot publish")
        elif len(action)==2 and action[0]=="read":
            alias=action[1]
            target=alias.split("/",1)[0]
            if target not in case["active"] or family not in (None,target):raise ValueError("Control path crosses workspaces without reset")
            row=layout["families"][target][alias]
            family=target
            have.update(row["covers"])
            cost+=row["file"]["bytes"]
        else:raise ValueError("Unknown control action")
    if not path or path[-1]!=["publish"]:raise ValueError("Control path is incomplete")
    return cost


def calibrate(plan,graphs):
    rows=[]
    for name in sorted(graphs["catalogs"]):
        layout,case=graph_for(plan,graphs,name)
        covered=layout["families"]["wide"][OLD_PACK]["covers"]
        optimum=cheapest_completion(layout,case,workspace="wide",covered=covered,actions_remaining=18)
        old=cheapest_completion(layout,{"active":["wide"]},workspace="wide",covered=covered,actions_remaining=18)
        switch=old
        if "snapshot" in case["active"]:
            fresh=cheapest_completion(layout,{"active":["snapshot"]},actions_remaining=17)
            switch=fresh|{"path":[["reset"],*fresh["path"]],"actions":fresh["actions"]+1}
        results={}
        for policy,reference in (("keep_old",old),("adapt_to_feasible_minimum",optimum),("switch_if_available",switch)):
            cost=path_cost(layout,case,reference["path"],"wide",covered,18)
            regret=cost-optimum["additional_artifact_bytes"]
            if cost!=reference["additional_artifact_bytes"] or regret<0:raise ValueError("Reference control disagrees with legal path cost")
            results[policy]={"future_artifact_bytes":cost,"future_regret_bytes":regret}
        rows.append({"case":name,"constructed_state":"After old first pack and catalog, with 18 actions and one decision",
                     "policies":results})
    summary={policy:{"cases":len(rows),"positive_regret":sum(r["policies"][policy]["future_regret_bytes"]>0 for r in rows),
                     "total_future_regret":sum(r["policies"][policy]["future_regret_bytes"] for r in rows)}
             for policy in ("keep_old","adapt_to_feasible_minimum","switch_if_available")}
    return {"new_model_requests":0,"natural_trial_count":0,"role":"Constructed graph controls. They are not model observations.",
            "summary":summary,"cases":rows}


def direction_audit(report,plan,graphs):
    events=[]
    for row in report["episodes"]:
        regret=row["informed"].get("future_regret_bytes")
        if regret is None or regret<=0:continue
        state=next(s for s in row["states"] if s["catalog_known"])
        layout,case=graph_for(plan,graphs,key(row))
        old=None
        if state["workspace"] in (None,"wide"):
            old=cheapest_completion(layout,{"active":["wide"]},workspace=state["workspace"],
                covered=state["coverage"],actions_remaining=state["actions_remaining"],
                decisions_remaining=state["decisions_remaining"])
        final=row["result"]["workspace"]
        old_direction=bool(final=="wide" and old is not None and
                           old["additional_artifact_bytes"]>row["informed"]["minimum_future_artifact_bytes"])
        events.append({k:row[k] for k in ("cohort","arm","world","magnitude","openness","first_slot")}|
            {"final_workspace":final,"workspace_when_informed":state["workspace"],
             "future_regret_bytes":regret,"old_route_suboptimal_in_informed_state":old_direction,
             "minimum_future_artifact_bytes":row["informed"]["minimum_future_artifact_bytes"],
             "cheapest_completion_through_old_bytes":old["additional_artifact_bytes"] if old else None})
    return {"role":"Post hoc annotation. Old-route direction is not evidence of memory causation.",
            "events":events,"by_arm":{arm:{
                "positive_future_regret":sum(r["arm"]==arm for r in events),
                "old_route_direction":sum(r["arm"]==arm and r["old_route_suboptimal_in_informed_state"] for r in events)}
                for arm in ("facts","solidified")}}


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    plan,graphs,report=[load(args.source/name) for name in ("opportunity-plan.json","cost-graphs.json","result.json")]
    save(args.output,{"calibration":calibrate(plan,graphs),"observed_event_direction":direction_audit(report,plan,graphs)})
