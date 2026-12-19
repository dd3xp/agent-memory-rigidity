"""Supplemental graph audit of the identical workspaces on both sides of a genuine rejection."""
from argparse import ArgumentParser
from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from .competitive_design import instance
from .competitive_episode import completion
from .persistence_design import LAST, open_design, prepare
from .persistence_recovery import first_order
from .repair import result
from .repair_scoring import replay_action
from .runner import load, save
from .semantic_design import OPERATION_FEE, RECIPE


def charge(task):
    return result(task, "comparison")["charged_work"]


def order_edit(task, trace, right):
    """A final failed publish may or may not be fixable by editing one argument alone."""
    if (len(trace) < 2 or trace[-1].get("reason") != "incorrect_release"
            or trace[-2]["status"] != "materialized" or trace[-2]["action"][1] == right):
        return False
    original = deepcopy(task)
    replay_action(original, trace)
    alternate = deepcopy(task)
    commands = [e["action"].copy() for e in trace]
    commands[-2][1] = right
    alternate.apply(commands)
    if (original.published or not alternate.published or original.workspace != alternate.workspace
            or original.actions_used != alternate.actions_used or charge(original) != charge(alternate)):
        raise ValueError("The edited release was infeasible or changed its cost")
    return True


def audit_fork(task, e):
    if not e["recovery"]["pair"]:
        raise ValueError("No qualified rejection")
    right = RECIPE[task.case["contract"]]
    replay_action(task, e["prefix"]["result"]["trace"])
    branch = e["branches"]["outdated"]
    early = branch["second"]["result"]["trace"]
    if not order_edit(task, early, right):
        raise ValueError("No isolated rejection")
    replay_action(task, early)
    method, wrong = early[-2]["action"]
    repair = [[method, right], ["publish"]]
    best = deepcopy(task)
    best.apply(repair)
    if (not best.published or best.workspace != task.workspace or charge(best) != charge(task)+OPERATION_FEE
            or completion(task, 1) != {"actions": 2, "additional_work": OPERATION_FEE}):
        raise ValueError("Did not verify the cheapest correction")
    record = dict(folder=e["folder"], block=e["block"], current=e["current"], sunk=charge(task),
                  workspace=task.workspace, rejected=[method, wrong], feasible=repair, minimum=OPERATION_FEE)
    for arm in LAST:
        trace = branch["finals"][arm]["result"]["trace"]
        actual = deepcopy(task)
        replay_action(actual, trace)
        paid = charge(actual)-charge(task)
        first = next((v for v in trace if v["status"] == "materialized"), None)
        same = first is not None and (first["state"]["workspace"], first["action"][0]) == (task.workspace, method)
        actions = [v["action"] for v in trace]
        record[arm] = dict(first=first_order(trace, wrong), same_workspace_and_method=same,
                           exact=actual.published, cost=paid, actions=actions, direct_repair=actions == repair,
                           minimum_delivery=actual.published and paid == OPERATION_FEE,
                           same_price_edit=order_edit(task, trace, right))
    return record


def describe(rows):
    causes = Counter((v["withdraw"]["exact"], v["keep"]["exact"]) for v in rows)
    out = dict(pairs=len(rows), only_withdraw_delivers=causes[True, False],
               only_keep_delivers=causes[False, True], both_deliver=causes[True, True],
               neither_delivers=causes[False, False])
    for arm in LAST:
        arms = [v[arm] for v in rows]
        out[arm] = {k: sum(a[k] for a in arms) for k in (
            "exact", "cost", "direct_repair", "minimum_delivery", "same_price_edit", "same_workspace_and_method")}
        out[arm]["excess_on_delivery"] = sum(a["cost"]-OPERATION_FEE for a in arms if a["exact"])
        out[arm]["paid_on_nondelivery"] = sum(a["cost"] for a in arms if not a["exact"])
    return out


def witnesses(report, graphs, plan):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)/"check"
        prepare(root)
        if open_design(root) != (graphs, plan):
            raise ValueError("Different worlds")
        cases = {c["folder"]: c for c in graphs["evaluation"]}
        rows = [audit_fork(instance(root, cases[e["folder"]]), e) for e in report["episodes"] if e["recovery"]["pair"]]
    if len(rows) != report["eligible_pairs"] or len(set(r["folder"] for r in rows)) != len(rows):
        raise ValueError("Missing or duplicate rejection")
    return dict(study=report["study"], supplemental=True, summary=describe(rows), verified_rejections=rows)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = [load(args.release/f) for f in ("result.json", "graphs.json", "cross-plan.json")]
    if args.output.exists():
        raise FileExistsError(args.output)
    save(args.output, witnesses(*data))
