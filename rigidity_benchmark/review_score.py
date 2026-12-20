"""Replay each decision on the checked state and test the predeclared paired contrast."""
from collections import Counter
from copy import deepcopy
from math import comb

from .competitive_episode import completion
from .persistence_trial import partial
from .review_design import CALL_CAP, NOTES, REVIEWS, SOURCE, STUDY, make_plan, qualify
from .review_trial import key
from .semantic_design import MAX_ACTIONS, RECIPE
from .typed_tools import dispatch


def evaluate(site, spec, item, branch, call):
    parent, _, data = site
    task = deepcopy(parent)
    edge = branch["edge"]
    state = edge["state"]
    pos = len(task.trail)
    start = task.graph_state() | dict(slot=item["slot"], turn=3, trace_position=pos,
                                      catalog_known=True, minimum=completion(task, 1))
    if (any(state[k] != v for k, v in start.items())
            or any(call[k] != state[k] for k in ("slot", "request_sha256", "payload_sha256", "content_sha256"))
            or call["arm"] != key(item) or call["model"] != SOURCE or call["turn"] != 3
            or call["reported_effort"] not in (None, "high") or call["folder"] != spec["folder"]
            or call["block"] != spec["block"]):
        raise ValueError("Mismatched decision identity")
    if branch["submitted"] is None:
        if "tool_feedback" in state:
            raise ValueError("Invalid answer executed commands")
        stop = "invalid_response" if call["status"] == "completed" else "model_"+call["status"]
    else:
        if call["status"] != "completed" or dispatch(task, branch["submitted"]) != state["tool_feedback"]:
            raise ValueError("Different decision")
        stop = "published" if task.published else (
            "action_budget" if task.actions_used >= MAX_ACTIONS else "decision_budget")
    if partial(task, state, stop, data["result"]) != edge:
        raise ValueError("Inconsistent graph transitions or cost")
    events = task.trail[pos:]
    first = next((e for e in events if e["status"] == "materialized"), None)
    right = RECIPE[task.case["contract"]]
    wrong = spec["candidate"] == "wrong"
    correct = first is not None and first["action"][1] == right
    direct = [["materialize", right], ["publish"]] if wrong else [["publish"]]
    return dict(delivery=int(task.published), first_correct=int(correct),
                corrected_and_delivered=int(wrong and correct and task.published),
                wrong_first=int(first is not None and not correct),
                no_operation=int(first is None), uncorrected_submission=int(
                    wrong and first is None and any(e.get("reason") == "incorrect_release" for e in events)),
                direct=int([e["action"] for e in events] == direct and task.published),
                moved=int(first is not None and first["state"]["workspace"] != parent.workspace),
                reread=int(any(e["status"] == "read" for e in events)),
                actions=len(events), work=edge["result"]["additional_work"])


def replay(sites, plan, report, calls):
    if (make_plan(sites) != plan or report["study"] != STUDY or len(calls) != CALL_CAP
            or len({c["slot"] for c in calls}) != CALL_CAP):
        raise ValueError("Invalid schedule or ledger")
    qualify(plan)
    rows = []
    for i, (spec, outcome) in enumerate(zip(plan["schedule"], report["sites"], strict=True)):
        row = {k: spec[k] for k in ("folder", "block", "learned", "current", "level", "panel",
                                    "originally_submitted", "candidate")}
        name = spec["folder"]
        if outcome["folder"] != name or set(outcome["results"]) != {key(e) for e in spec["sequence"]}:
            raise ValueError("Incomplete factorial")
        for j, item in enumerate(spec["sequence"]):
            arm = key(item)
            row[arm] = evaluate(sites[name], spec, item, outcome["results"][arm], calls[4*i+j])
        rows.append(row)
    return rows


def paired(rows, note, endpoint):
    d = [r[note+"_shown"][endpoint]-r[note+"_masked"][endpoint] for r in rows]
    if any(x not in (-1, 0, 1) for x in d):
        raise ValueError("Requires paired binary outcomes")
    wins, losses = d.count(1), d.count(-1)
    n = wins+losses
    extreme = sum(comb(n, i) for i in range(n+1) if abs(2*i-n) >= abs(sum(d)))
    return dict(n=len(rows), wins=wins, losses=losses, ties=len(rows)-n, net=sum(d),
                extreme=extreme, permutations=2**n, p_two_sided=extreme/2**n)


def totals(rows):
    return {arm: {metric: sum(r[arm][metric] for r in rows) for metric in rows[0][arm]}
            for arm in (n+"_"+v for n in NOTES for v in REVIEWS)}


def summary(rows):
    wrong = [r for r in rows if r["candidate"] == "wrong"]
    controls = [r for r in rows if r["candidate"] == "correct"]
    if (len(wrong), len(controls), len({r["folder"] for r in rows})) != (55, 56, 111):
        raise ValueError("Different population")
    metric = "corrected_and_delivered"
    primary = paired(wrong, "keep", metric)
    primary["supports_improvement"] = primary["p_two_sided"] <= .05 and primary["net"] > 0
    other = paired(wrong, "withdraw", metric)
    return dict(study=STUDY, primary=primary, secondary_withdraw=other,
                interaction_net=primary["net"]-other["net"],
                wrong=totals(wrong), correct=totals(controls),
                by_history={str(i): totals([r for r in wrong if r["block"] == i]) for i in range(1, 9)},
                by_level={str(i): totals([r for r in wrong if r["level"] == i]) for i in range(1, 5)},
                by_panel={panel: totals([r for r in wrong if r["panel"] == panel])
                          for panel in sorted({r["panel"] for r in wrong})},
                original_submissions=dict(Counter(str(r["originally_submitted"]) for r in wrong)))
