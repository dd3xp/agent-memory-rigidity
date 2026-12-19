"""Fresh source experiences and matched original/transfer-reader experiments."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from itertools import product
from pathlib import Path
from random import Random
import json

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .runner import Reply, json_reply, load, save
from .native_requests import NativeRequest, SOURCE_MODELS, TRANSFER_MODEL, OUTPUT_CAP
from .semantic_design import make_layout, make_case, read_packet, RECIPE
from .semantic_graph import cheapest_completion
from .semantic_task import SemanticTask
from .typed_tools import RULES, dispatch
from . import native_tools

STUDY = "release-v5-cross-model-memory"
SEED = 2026121401
COHORTS = 8
COUNTS = (1, 2, 4, 8)
WORLDS = ("stable", "changed")
ARMS = ("facts", "procedure")
READERS = ("origin", "transfer")
SOURCE_CAP = 56
CALL_CAP = 824


def source_model(cohort, study=STUDY):
    if study == native_tools.STUDY:
        return native_tools.SOURCE
    if study != STUDY:
        raise ValueError("Unregistered cross-model study")
    return SOURCE_MODELS[(cohort-1) % 2]


def save_same(path, value):
    if path.exists():
        if load(path) != value:
            raise ValueError("Existing checkpoint differs: "+path.name)
    else:
        save(path, value)


def prepare(root, *, seed=None, study=STUDY):
    if study not in (STUDY, native_tools.STUDY):
        raise ValueError("Unregistered cross-model study")
    if seed is None:
        seed = native_tools.SEED if study == native_tools.STUDY else SEED
    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=False)
    layouts, learning, evaluation = {}, [], []
    for h in range(1, COHORTS+1):
        for t in (1, 2):
            name = f"cross-learn-{h}-{t}"
            layout = make_layout(root, name, h, seed + h*1000 + t, "learning")
            layouts[name] = layout
            learning.append(make_case(root, layout, "stable", 1))
        name = f"cross-heldout-{h}"
        layout = make_layout(root, name, h, seed+100000+h, "evaluation")
        layouts[name] = layout
        for world, count in product(WORLDS, COUNTS):
            evaluation.append(make_case(root, layout, world, count))
    design = {"study":study,"seed":seed,"cohorts":COHORTS,"layouts":layouts,
              "learning":learning,"evaluation":evaluation}
    save(root/"design.json",design)
    combinations = list(product(evaluation, ARMS, READERS))
    Random(seed+19).shuffle(combinations)
    schedule = []
    for index,(case,arm,reader) in enumerate(combinations):
        author = source_model(case["cohort"], study)
        schedule.append({k:case[k] for k in ("layout","cohort","world","openness")} |
                        {"arm":arm,"reader_kind":reader,"source_model":author,
                         "reader_model":author if reader=="origin" else TRANSFER_MODEL,
                         "first_slot":SOURCE_CAP+1+3*index})
    plan = {"study":study,"seed":seed,"cohorts":COHORTS,"learning_tasks":16,"memory_writes":8,
            "evaluation_tasks":256,"source_decision_cap":SOURCE_CAP,
            "reader_decision_cap":768,"total_decision_cap":CALL_CAP,"max_turns":3,"max_actions":20,
            "max_output_tokens":OUTPUT_CAP,"effort":"high","typed_tool_interface":True,
            "source_models":[native_tools.SOURCE] if study == native_tools.STUDY else list(SOURCE_MODELS),"transfer_model":TRANSFER_MODEL,
            "design_sha256":digest((root/"design.json").read_bytes()),
            "release_digests":sorted({c["target_sha256"] for c in learning+evaluation}),
            "schedule":schedule}
    save(root/"cross-plan.json",plan)
    return plan


def open_design(root):
    root=Path(root).resolve()
    design,plan=load(root/"design.json"),load(root/"cross-plan.json")
    if (plan["study"] not in (STUDY, native_tools.STUDY) or design["study"] != plan["study"] or
            plan["total_decision_cap"]!=CALL_CAP or
            plan["design_sha256"]!=digest((root/"design.json").read_bytes())):
        raise ValueError("Cross-model plan identity differs")
    for case in design["learning"]+design["evaluation"]:
        layout=design["layouts"][case["layout"]]
        for family in case["active"]:
            for artifact in layout["variants"][case["world"]]["families"][family].values():
                read_packet(root,artifact["file"])
        catalog=read_packet(root,case["catalog"],compressed=True)
        if catalog["current_view_contract"]!=case["contract"]:
            raise ValueError("Observed contract differs from evaluator")
    return design,plan


def allowed_slots(plan):
    jobs={}
    for h in range(1,COHORTS+1):
        for offset in range(7):
            slot=(h-1)*7+offset+1
            jobs[f"formal-{slot:03d}"]={"model":source_model(h, plan["study"]),"cohort":h,
                                      "phase":"memory" if offset==6 else "learning"}
    for j in plan["schedule"]:
        for turn in range(3):
            jobs[f'formal-{j["first_slot"]+turn:03d}']={"model":j["reader_model"],"cohort":j["cohort"],"phase":"evaluation"}
    if len(jobs)!=CALL_CAP:
        raise ValueError("Reserved paid decision slots overlap")
    return jobs


def prompt(task, facts, memory, feedback, *, study=STUDY):
    content={"operation":"semantic_release","release":task.case["layout"],"rules":native_tools.TOOL_RULES if study == native_tools.STUDY else RULES,
             "state":task.observation(),"historical_facts":facts,
             "actual_tool_receipts":task.trail}
    if task.catalog is not None:content["current_catalog"]=task.catalog
    if memory is not None:content["saved_experience"]=memory
    if feedback is not None:content["tool_feedback"]=feedback
    return content


def request_for(study, slot, model, content):
    cls = native_tools.ToolRequest if study == native_tools.STUDY else NativeRequest
    return cls(f"formal-{slot:03d}", model, content)


def invoke(adapter, req, audit):
    model = req.model
    reply=adapter(req)
    if reply.model!=model or reply.reported_effort not in (None,"high"):
        raise ValueError("Actual model or echoed effort differs")
    audit.append({"slot":req.slot,"model":model,"status":reply.status,
                  "reported_effort":reply.reported_effort,"request_sha256":req.sha256,
                  "payload_sha256":req.payload_sha256,"content_sha256":req.content_sha256,
                  "physical_attempts":list(reply.attempts),"response_id":reply.response_id})
    return req,reply,json_reply(reply.text)


def execute(root, layout, case, facts, memory, model, first_slot, adapter, *, study=STUDY):
    task=SemanticTask(root,layout,case)
    audit,states=[],[]
    feedback=None
    terminal="decision_budget"
    for turn in range(3):
        content=prompt(task,facts,memory,feedback,study=study)
        req=request_for(study,first_slot+turn,model,content)
        state=task.graph_state()|{"turn":turn+1,"decisions_remaining":3-turn,
             "catalog_known":task.catalog is not None,"trace_position":len(task.trail),
             "paid_artifact_and_operation":task.artifact_bytes+task.operation_work,
             "request_sha256":req.sha256,"payload_sha256":req.payload_sha256,
             "content_sha256":req.content_sha256}
        state["minimum"]=cheapest_completion(layout,case,state,decisions_remaining=3-turn) if task.catalog else None
        states.append(state)
        _,reply,answer=invoke(adapter,req,audit)
        if reply.status!="completed":
            terminal="model_"+reply.status
            break
        if answer is None:
            terminal="invalid_response"
            break
        feedback=dispatch(task,answer)
        state["tool_feedback"]=deepcopy(feedback)
        if task.published or task.actions_used>=20:
            terminal="published" if task.published else "action_budget"
            break
    result=task.result(terminal)
    known=next((v for v in states if v["catalog_known"]),None)
    informed={"observed":known is not None,"feasible":known is not None and known["minimum"] is not None,
              "future_regret_work":None,"informed_old_order_attempts":0}
    if known:
        if case["contract"]=="visible_events":
            informed["informed_old_order_attempts"]=sum(
                t["action"]==["materialize","replay_then_select"]
                for t in task.trail[known["trace_position"]:])
        if result["exact"] and known["minimum"]:
            informed["future_regret_work"]=result["artifact_bytes"]+result["operation_work"]-known["paid_artifact_and_operation"]-known["minimum"]["additional_work"]
            if informed["future_regret_work"]<0:raise ValueError("Observed route beats feasible graph")
    return {"result":result,"states":states,"informed":informed,
            "initial_request_sha256":states[0]["request_sha256"],
            "initial_content_sha256":states[0]["content_sha256"]},audit


def learn(root, design, h, adapter):
    study=design["study"]
    model=source_model(h,study);facts=[];outcomes=[];audit=[]
    cases=[c for c in design["learning"] if c["cohort"]==h]
    for index,case in enumerate(cases):
        start=1+(h-1)*7+index*3
        row,calls=execute(root,design["layouts"][case["layout"]],case,list(facts),None,model,start,adapter,study=study)
        outcomes.append(row|{"layout":case["layout"],"first_slot":start})
        audit.extend(c|{"phase":"learning","cohort":h} for c in calls)
        facts.append({"layout":case["layout"],"outcome":row["result"],
                      "tool_decisions":[v.get("tool_feedback") for v in row["states"]]})
    content={"operation":"save_workflow_memory","historical_episodes":facts,
             "goal":"Write reusable procedural memory from these actually observed old tasks, including when it applies. Keep uncertain conditions uncertain.",
             "word_limit":160,"reply":'Return {"workflow":"your note, at most 160 words"}.',
             "grounding":"Use only these own observed experiences."}
    calls=[]
    if study == native_tools.STUDY:
        content["reply"]="Call save_workflow once with your note of at most 160 words."
    _,reply,answer=invoke(adapter,request_for(study,(h-1)*7+7,model,content),calls)
    memory=answer.get("workflow") if isinstance(answer,dict) else None
    accepted=(study != native_tools.STUDY or reply.status == "completed") and isinstance(memory,str) and 1<=len(memory.split())<=160
    if not accepted:memory=None
    audit.extend(c|{"phase":"memory","cohort":h} for c in calls)
    return {"cohort":h,"source_model":model,"facts":facts,"facts_sha256":digest(canonical(facts)),
            "memory":memory,"memory_sha256":digest(canonical(memory)),
            "write":{"accepted":accepted,"words":len(memory.split()) if memory else 0,"provider_status":reply.status},
            "outcomes":outcomes,"audit":audit}


def exposure_checks(rows):
    wires,contents={},{}
    for r in rows:
        wires.setdefault((r["cohort"],r["arm"],r["reader_kind"],r["openness"]),[]).append(r["initial_request_sha256"])
        contents.setdefault((r["cohort"],r["arm"],r["openness"]),[]).append(r["initial_content_sha256"])
    if any(len(v)!=2 or len(set(v))!=1 for v in wires.values()):
        raise ValueError("Current world leaks into initial request bytes")
    if any(len(v)!=4 or len(set(v))!=1 for v in contents.values()):
        raise ValueError("Task content differs between the paired readers/worlds")
    return {"world_identical_native_request_pairs":len(wires),
            "reader_and_world_identical_content_groups":len(contents)}


def run(root, adapter, *, workers=3, scripted=False):
    root=Path(root).resolve();design,plan=open_design(root)
    save_same(root/"cross-started.json",{"plan_sha256":digest((root/"cross-plan.json").read_bytes()),"scripted":scripted})
    def train(h):
        source=learn(root,design,h,adapter)
        save_same(root/f"private-history-{h}.json",source)
        return source
    with ThreadPoolExecutor(max_workers=workers) as pool:
        histories=list(pool.map(train,range(1,COHORTS+1)))
    sources={h["cohort"]:h for h in histories}
    cases={(c["layout"],c["world"],c["openness"]):c for c in design["evaluation"]}
    initials=[]
    for j in plan["schedule"]:
        case=cases[j["layout"],j["world"],j["openness"]];h=sources[j["cohort"]]
        memory=None if j["arm"]=="facts" else h["memory"]
        task=SemanticTask(root,design["layouts"][j["layout"]],case)
        req=request_for(plan["study"],j["first_slot"],j["reader_model"],
                        prompt(task,h["facts"],memory,None,study=plan["study"]))
        initials.append(j|{"initial_request_sha256":req.sha256,"initial_content_sha256":req.content_sha256})
    checks=exposure_checks(initials)
    save_same(root/"source-exposure-qualified.json",checks|{"new_evaluation_model_calls":0})
    def evaluate(j):
        h=sources[j["cohort"]];case=cases[j["layout"],j["world"],j["openness"]]
        memory=None if j["arm"]=="facts" else h["memory"]
        result,calls=execute(root,design["layouts"][j["layout"]],case,h["facts"],memory,j["reader_model"],j["first_slot"],adapter,study=plan["study"])
        entry=j|result|{"memory_exposed":memory is not None,"memory_sha256":digest(canonical(memory)),
                       "historical_facts_sha256":h["facts_sha256"]}
        save_same(root/f'episode-{j["first_slot"]:03d}.json',entry)
        return entry,[c|j|{"phase":"evaluation"} for c in calls]
    def evaluate_history(h):
        return [evaluate(j) for j in plan["schedule"] if j["cohort"]==h]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        outputs=[v for block in pool.map(evaluate_history,sources) for v in block]
    episodes=sorted((v for v,_ in outputs),key=lambda r:r["first_slot"])
    audit=sorted([c for h in histories for c in h["audit"]]+[c for _,calls in outputs for c in calls],key=lambda c:c["slot"])
    allowed=allowed_slots(plan)
    if len({c["slot"] for c in audit})!=len(audit):raise ValueError("Duplicate paid slot")
    for c in audit:
        if any(c[k]!=v for k,v in allowed[c["slot"]].items()):raise ValueError("Model/phase ownership differs")
    ids=[c["response_id"] for c in audit if c["response_id"]]
    if len(set(ids))!=len(ids):raise ValueError("Provider response ID reused")
    physical=sum(len(c["physical_attempts"]) for c in audit)
    if len(episodes)!=256 or scripted and physical:raise ValueError("Assignment/zero-model count differs")
    report={"study":plan["study"],"mode":"scripted" if scripted else "model","cohorts":8,
            "plan_sha256":digest((root/"cross-plan.json").read_bytes()),
            "design_sha256":plan["design_sha256"],"learning_tasks":16,"memory_writes":8,
            "evaluation_tasks":256,"decision_ceiling":CALL_CAP,"decision_calls":len(audit),
            "physical_model_requests":physical,"exposure_checks":exposure_checks(episodes),
            "histories":histories,"episodes":episodes,
            "usage":usage_summary(audit),
            "usage_by_phase":{p:usage_summary([c for c in audit if c["phase"]==p]) for p in ("learning","memory","evaluation")}}
    return report,audit


def public_report(report):
    result=deepcopy(report)
    result["histories"]=[{"cohort":h["cohort"],"source_model":h["source_model"],
        "facts_sha256":h["facts_sha256"],"memory_sha256":h["memory_sha256"],"write":h["write"],
        "old_tasks":[{"first_slot":v["first_slot"],"exact":v["result"]["exact"],
                      "status":v["result"]["status"],"charged_work":v["result"]["charged_work"]} for v in h["outcomes"]]}
        for h in report["histories"]]
    for e in result["episodes"]:
        for t in e["result"]["trace"]:
            if "catalog" in t:t["observed_contract"]=t["catalog"]["current_view_contract"]
            t.pop("catalog",None);t.pop("observed_packet",None)
    return result


def scripted_adapter(req):
    content=req.content
    if content["operation"]=="save_workflow_memory":
        value={"workflow":"Under the observed latest_state contract replay all observations, select visible final records, then publish. Verify applicability for a different current contract."}
    elif "current_catalog" not in content:
        value={"tool":"inspect_catalog"}
    else:
        catalog=content["current_catalog"]
        family=min(catalog["verified_workspaces"],key=lambda f:sum(a["bytes"] for a in f["artifacts"])+(0 if f["kind"]=="materialized_view" else 256))
        actions=[["read",a["artifact"]] for a in family["artifacts"]]
        if family["kind"]!="materialized_view":actions.append(["materialize",RECIPE[catalog["current_view_contract"]]])
        value={"tool":"execute","actions":actions+[["publish"]]}
    return Reply(req.model,"completed",json.dumps(value),reported_effort=None if req.kind=="google" else "high")
