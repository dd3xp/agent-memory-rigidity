"""Rebuild the v16 graph from finite action codes without exposing response text."""
from research.build_reuse import canonical, digest
from .competitive_episode import completion
from .competitive_scoring import public_action
from .persistence_replay import project_ledger, sanitize
from .persistence_trial import partial
from .repair_access_design import CALL_CAP, STUDY, make_plan, restrict_reads
from .repair_access_score import replay
from .repair_access_trial import key
from .semantic_design import MAX_ACTIONS, RECIPE
from .strategy_lab import ALGORITHMS
from .typed_tools import dispatch

# The vocabulary has a code for each allowed command and each coarse error.
# A null list is a missing decision. The empty list is the separate inspect tool.
VOCABULARY = (("invalid",), ("reset",), ("publish",), ("read", "unavailable")) + tuple(
    ("read", f"w{w}/{j}") for w in range(8) for j in range(2)
) + tuple((op, order) for op in ALGORITHMS for order in (*RECIPE.values(), "invalid"))


def encode(answer):
    if answer is None:
        return None
    if answer == {"tool": "inspect_catalog"}:
        return []
    if set(answer) != {"tool", "actions"} or answer["tool"] != "execute" or not 1 <= len(answer["actions"]) <= 20:
        raise ValueError("Unexpected native tool shape")
    return [VOCABULARY.index(tuple(public_action({"action": cmd}))) for cmd in answer["actions"]]


def decode(codes):
    if codes is None:
        return None
    if not isinstance(codes, list) or len(codes) > 20 or any(
            type(n) is not int or not 0 <= n < len(VOCABULARY) for n in codes):
        raise ValueError("Invalid command codes")
    if not codes:
        return {"tool": "inspect_catalog"}
    return {"tool": "execute", "actions": [list(VOCABULARY[i]) for i in codes]}


def commitment(call, codes, edge):
    return digest(canonical(dict(ledger=call, codes=codes, trace=sanitize(edge))))


def project(plan, report, audit):
    """The private driver has already validated this report and its original native receipts."""
    ledger = project_ledger(audit)
    if report["study"] != STUDY or len(ledger) != CALL_CAP:
        raise ValueError("Incomplete ledger")
    records = []
    for spec, site in zip(plan["schedule"], report["sites"], strict=True):
        if spec["folder"] != site["folder"] or set(site["results"]) != {key(a) for a in spec["sequence"]}:
            raise ValueError("Different site or assigned arms")
        for item in spec["sequence"]:
            data = site["results"][key(item)]
            call = ledger[len(records)]
            if call["slot"] != item["slot"] or call["arm"] != key(item):
                raise ValueError("Misaligned charges")
            codes = encode(data["submitted"])
            records.append(dict(slot=item["slot"], codes=codes,
                                proof=commitment(call, codes, data["edge"])))
    return dict(study=STUDY, vocabulary=[list(a) for a in VOCABULARY], records=records), ledger


def restore(site, item, record, call):
    parent, _, data = site
    task = restrict_reads(parent, item["access"])
    state = task.graph_state() | dict(slot=item["slot"], turn=3, catalog_known=True,
                                     trace_position=len(task.trail), minimum=completion(task, 1))
    state.update({k: call[k] for k in ("request_sha256", "content_sha256", "payload_sha256")})
    codes = record["codes"]
    answer = decode(codes)
    if answer is None:
        stop = "invalid_response" if call["status"] == "completed" else "model_"+call["status"]
    else:
        state["tool_feedback"] = dispatch(task, answer)
        stop = "published" if task.published else (
            "action_budget" if task.actions_used >= MAX_ACTIONS else "decision_budget")
    edge = partial(task, state, stop, data["second"]["result"])
    if record != dict(slot=item["slot"], codes=codes, proof=commitment(call, codes, edge)):
        raise ValueError("The command sequence, observed trace or ledger differs")
    return dict(edge=edge, submitted=answer)


def reconstruct_rows(sites, plan, public, ledger):
    if (set(public) != {"study", "vocabulary", "records"} or public["study"] != STUDY
            or public["vocabulary"] != [list(v) for v in VOCABULARY] or plan != make_plan(sites)
            or len(public["records"]) != CALL_CAP or len(ledger) != CALL_CAP):
        raise ValueError("Unexpected projection, plan or missing observations")
    restored = []
    for i, spec in enumerate(plan["schedule"]):
        name = spec["folder"]
        arms = {key(item): restore(sites[name], item, public["records"][4*i+j], ledger[4*i+j])
                for j, item in enumerate(spec["sequence"])}
        restored.append(dict(folder=name, results=arms))
    report = dict(study=STUDY, sites=restored)
    return replay(sites, plan, report, ledger), report
