"""Exploratory graph certificates for every unfinished note-exposed parent in v17."""
from argparse import ArgumentParser
from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from .competitive_design import instance
from .competitive_episode import completion
from .persistence_witness import charge, order_edit
from .repair_scoring import replay_action
from .runner import load, save
from .semantic_design import RECIPE, OPERATION_FEE
from .strategy_lab import method
from .withdrawal_design import open_design, prepare
from .withdrawal_policy import rejected
from .withdrawal_replay import reconstruct


def bundle(task, name):
    pair = task.families[name]
    return tuple(pair[f"{name}/{i}"]["file"]["sha256"] for i in (0, 1))


def direct(task, target):
    """Execute the cheapest suffix if it uses just the already staged candidate or inputs."""
    candidate = task.graph_state()["candidate"]
    optimum = completion(task, 1)
    if optimum is None or optimum["additional_work"] > OPERATION_FEE:
        return None
    commands = [["publish"]]
    if candidate != "correct":
        commands.insert(0, [method(task.staged), target])
    test = deepcopy(task)
    test.apply(commands)
    if (not test.published or test.workspace != task.workspace
            or charge(test)-charge(task) != optimum["additional_work"]
            or test.actions_used-task.actions_used != optimum["actions"]):
        raise ValueError("No local shortest-path witness")
    return commands


def fork(task, e):
    note = e["branches"]["note"]
    second = note["second"]["result"]["trace"]
    replay_action(task, e["prefix"]["result"]["trace"])
    right = RECIPE[task.case["contract"]]
    edit = order_edit(task, second, right)
    replay_action(task, second)
    commands = direct(task, right)
    origin = task.workspace
    row = dict(folder=e["folder"], block=e["block"], learned=e["learned"], current=e["current"],
               condition="stable" if e["learned"] == e["current"] else "changed",
               trigger=rejected(second), candidate=task.graph_state()["candidate"], origin=origin,
               original_order=task.recipe, second_order_edit=edit, minimum=completion(task, 1),
               shortest_local=commands, sunk=charge(task))
    for arm in ("keep", "withdraw"):
        trace = note["finals"][arm]["result"]["trace"]
        end = deepcopy(task)
        replay_action(end, trace)
        first = next((a for a in trace if a["status"] == "materialized"), None)
        location = first["state"]["workspace"] if first else None
        if not first:
            route = "no_operation"
        elif not origin:
            route = "first_workspace"
        elif origin == location:
            route = "same_workspace"
        elif bundle(task, origin) == bundle(task, location):
            route = "copied_pair"
        else:
            route = "different_files"
        outcome = "none" if not first else ("right" if first["action"][1] == right else "wrong")
        repeat = bool(first and task.recipe and first["action"][1] == task.recipe)
        actions = [a["action"] for a in trace]
        row[arm] = dict(first=outcome, route=route, repeated_order=repeat, delivered=end.published,
                        paid=charge(end)-charge(task), direct=commands == actions and end.published,
                        same_cost_edit=order_edit(task, trace, right), actions=actions)
    return row


def describe(rows):
    data = dict(n=len(rows), local=sum(bool(r["shortest_local"]) for r in rows),
                second_order_edit=sum(r["second_order_edit"] for r in rows))
    for arm in ("keep", "withdraw"):
        a = [r[arm] for r in rows]
        data[arm] = {k: sum(x[k] for x in a) for k in ("delivered", "direct", "paid", "same_cost_edit")}
        data[arm]["route_first"] = dict(Counter(x["route"]+"/"+x["first"] for x in a))
        data[arm]["no_delivery_work"] = sum(x["paid"] for x in a if not x["delivered"])
        data[arm]["repeat_wrong"] = sum(x["repeated_order"] and x["first"] == "wrong" for x in a)
    return data


def evidence(report, graphs, plan, ledger):
    assigned, _ = reconstruct(report, graphs, plan, ledger)
    cases = {c["folder"]: c for c in graphs["evaluation"]}
    rows = []
    with TemporaryDirectory() as tmp:
        root = Path(tmp)/"graphs"
        prepare(root)
        if open_design(root) != (graphs, plan):
            raise ValueError("Different release graph")
        for r, e in zip(assigned, report["episodes"], strict=True):
            if r["paired"]:
                row = fork(instance(root, cases[r["folder"]]), e)
                if (row["trigger"] != r["trigger"] or any(
                        row[a]["paid"]+row["sunk"] != r[k]["work"] or row[a]["delivered"] != r[k]["delivered"]
                        for a, k in (("keep", "always"), ("withdraw", "once")))):
                    raise ValueError("Mismatched opportunity")
                rows.append(row)
    groups = {}
    for condition in ("stable", "changed"):
        for trigger in (True, False):
            for candidate in ("none", "wrong", "correct"):
                name = "/".join([condition, "rejected" if trigger else "other", candidate])
                groups[name] = describe([x for x in rows if x["condition"] == condition
                                         and x["trigger"] == trigger and x["candidate"] == candidate])
    if sum(g["n"] for g in groups.values()) != report["eligible_pairs"]:
        raise ValueError("Unclassified continuation")
    return dict(exploratory=True, new_requests=0, pairs=len(rows), groups=groups, witnesses=rows)


def export(source, output):
    save(output, evidence(*(load(source/name) for name in
                            ("result.json", "graphs.json", "cross-plan.json", "model-decisions.json"))))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    export(args.source, args.output)
