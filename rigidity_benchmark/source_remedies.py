"""Exploratory graph witnesses. Change a single order argument, never rerun a model."""
from argparse import ArgumentParser
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from .competitive_design import instance
from .competitive_episode import completion
from .repair import result
from .repair_scoring import replay_action
from .runner import load, save
from .semantic_design import CONTRACT, RECIPE
from .source_analysis import assignments
from .source_design import ARMS, PHYSICAL, STUDY, open_design, prepare
from .source_score import transition


def witness(task, fork, current):
    """Require a genuine wrong first operation, and its immediate rejection in the same batch."""
    early = fork["result"]["trace"][:fork["second_end"]-len(task.trail)]
    first = next((i for i, e in enumerate(early) if e["status"] == "materialized"), None)
    correct = RECIPE[CONTRACT[PHYSICAL[current]]]
    if first is None or early[first]["action"][1] == correct:
        raise ValueError("Not a wrong first order")
    if (first != len(early)-2 or early[-1]["action"] != ["publish"]
            or early[-1].get("reason") != "incorrect_release"):
        return {"local_edit_verified": False}
    original, changed = deepcopy(task), deepcopy(task)
    replay_action(original, early)
    before = result(original, "comparison")["charged_work"]
    commands = [e["action"].copy() for e in early]
    commands[first][1] = correct
    changed.apply(commands)
    after = result(changed, "comparison")["charged_work"]
    if (original.published or not changed.published or original.workspace != changed.workspace
            or before != after or original.actions_used != changed.actions_used):
        raise ValueError("The one-argument witness changed other resources or failed")
    minimum = completion(original, 1) if len(fork["states"]) == 2 else None
    if minimum:
        alternative = deepcopy(original)
        alternative.apply([commands[first], ["publish"]])
        if (not alternative.published or minimum["actions"] != 2
                or result(alternative, "comparison")["charged_work"]-before != minimum["additional_work"]):
            raise ValueError("Minimum post-rejection repair did not verify")
    end = fork["result"]
    return dict(local_edit_verified=True, workspace=original.workspace, method=commands[first][0],
                second_work=before, final_delivery=int(end["exact"]), repair_minimum=minimum,
                spent_after_rejection=end["charged_work"]-before)


def count(rows):
    verified = [r for r in rows if r["local_edit_verified"]]
    fixed = [r for r in verified if r["final_delivery"]]
    lost = [r for r in verified if not r["final_delivery"]]
    return dict(wrong_first=len(rows), verified=len(verified), available=sum(bool(r["repair_minimum"]) for r in verified),
                eventually_fixed=len(fixed), not_delivered=len(lost),
                extra_work_fixed=sum(r["spent_after_rejection"] for r in fixed),
                extra_work_unfinished=sum(r["spent_after_rejection"] for r in lost),
                minimum_cost_fixes=sum(r["spent_after_rejection"] == r["repair_minimum"]["additional_work"]
                                       for r in fixed if r["repair_minimum"]))


def diagnose(report, graphs, plan):
    rows = {r["first_slot"]: r for r in assignments(report, graphs)}
    cases = {c["folder"]: c for c in graphs["evaluation"]}
    edits = []
    with TemporaryDirectory() as d:
        root = Path(d)/"remedies"
        prepare(root)
        if open_design(root) != (graphs, plan):
            raise ValueError("Design changed")
        for e in report["episodes"]:
            row = rows[e["first_slot"]]
            if row["gate"] != "eligible":
                continue
            task = instance(root, cases[e["folder"]])
            replay_action(task, e["prefix"]["trace"])
            for a in ARMS:
                if not row[a]["wrong"]:
                    continue
                entry = witness(task, e["continuations"][a], e["current"])
                edits.append(entry | dict(block=e["block"], current=e["current"], level=e["level"],
                                          arm=a, matched=row["matched"], switch=transition(row["bare"], row[a])))
    groups = {}
    for c in PHYSICAL:
        groups[c] = {}
        for a in ARMS:
            part = [r for r in edits if r["current"] == c and r["arm"] == a and r["matched"]]
            groups[c][a] = dict(all_wrong=count(part),
                                from_correct=count([r for r in part if r["switch"] == "correct_to_wrong"]))
    return dict(study=STUDY, scope="exploratory", all_gated=count(edits), matched=groups, witnesses=edits)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = diagnose(*(load(args.source/f) for f in ("result.json", "graphs.json", "cross-plan.json")))
    save(args.output, data)
