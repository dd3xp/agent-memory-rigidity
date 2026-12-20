"""Supplemental graph checks for work, rereads and one-argument repair after rejection."""
from argparse import ArgumentParser
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from .localization_analysis import replay
from .localization_design import STUDY, reconstruct
from .localization_report import ARMS, NOTES, choice
from .persistence_witness import charge, order_edit
from .repair_scoring import replay_action
from .runner import load, save
from .semantic_design import OPERATION_FEE, RECIPE


def decompose(parent, outcome, trace):
    """Count charged reads by file digest, regardless of which path produced a delivery."""
    previous = {e["artifact_sha256"] for e in parent.trail if e["status"] == "read"}
    same = sum(e["charged_bytes"] for e in trace if e["status"] == "read"
               and e["artifact_sha256"] in previous)
    task = deepcopy(parent)
    replay_action(task, trace)
    delta = {k: getattr(task, k)-getattr(parent, k)
             for k in ("artifact_bytes", "catalog_bytes", "operation_work")}
    if (sum(delta.values()) != outcome["work"] or sum(delta.values()) != charge(task)-charge(parent)
            or same > delta["artifact_bytes"] or task.published != outcome["delivery"]
            or task.published and outcome["work"] < OPERATION_FEE):
        raise ValueError("Incorrect graph charges")
    right = RECIPE[parent.case["contract"]]
    edit = order_edit(parent, trace, right)
    return dict(first=choice(outcome), actions=[e["action"] for e in trace],
                accepted=int(task.published), same_cost_order_edit=int(edit),
                prior_input_bytes=same, other_input_bytes=delta["artifact_bytes"]-same,
                minimum_delivery=int(task.published and outcome["work"] == OPERATION_FEE),
                delivered_excess=outcome["work"]-OPERATION_FEE if task.published else 0,
                nondelivery_work=0 if task.published else outcome["work"], **delta)


def paired_detail(sites, report, rows):
    detail = []
    for episode, row in zip(report["sites"], rows, strict=True):
        name = row["folder"]
        if name != episode["folder"]:
            raise ValueError("Wrong shared parent")
        task = sites[name][0]
        detail.append(dict(folder=name, parent_work=charge(task), arms={
            a: decompose(task, row[a], episode["results"][a]["result"]["trace"]) for a in ARMS}))
    return detail


def summarize(detail):
    totals = {}
    for a in ARMS:
        records = [r["arms"][a] for r in detail]
        s = {k: sum(r[k] for r in records) for k in records[0] if k not in ("first", "actions")}
        s["work"] = s["artifact_bytes"]+s["catalog_bytes"]+s["operation_work"]
        if (s["work"] != s["delivered_excess"]+s["nondelivery_work"]+s["accepted"]*OPERATION_FEE
                or s["prior_input_bytes"]+s["other_input_bytes"] != s["artifact_bytes"]):
            raise ValueError("Incomplete work decomposition")
        totals[a] = s
    persistence = {}
    for note in NOTES:
        pairs = [(r["arms"][note+"_receipt"], r["arms"][note+"_verified"]) for r in detail]
        persistence[note] = dict(
            both_repeat=sum(a["first"] == b["first"] == "repeat" for a, b in pairs),
            both_repeat_changed_actions=sum(a["first"] == b["first"] == "repeat" and a["actions"] != b["actions"]
                                            for a, b in pairs),
            unchanged_actions=sum(a["actions"] == b["actions"] for a, b in pairs))
    return dict(study=STUDY, supplemental=True, parents=len(detail), minimum=OPERATION_FEE,
                totals=totals, paired_actions=persistence, details=detail)


def evidence(parent, source):
    data, plan, ledger = [load(source/n) for n in ("result.json", "plan.json", "model-decisions.json")]
    with TemporaryDirectory() as tmp:
        sites = reconstruct(parent, Path(tmp)/"worlds")
        rows = replay(sites, plan, data, ledger)
        return summarize(paired_detail(sites, data, rows))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("parent_release", type=Path)
    parser.add_argument("release", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, evidence(args.parent_release, args.release))
