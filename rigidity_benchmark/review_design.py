"""Freeze the pre-publication boundary for every v17 note-exposed candidate."""
from argparse import ArgumentParser
from collections import Counter
from copy import deepcopy
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .competitive_design import instance
from .competitive_episode import completion
from .repair import result
from .repair_scoring import visible
from .runner import load, save
from .semantic_design import MAX_ACTIONS, OPERATION_FEE, RECIPE
from .typed_tools import dispatch
from .withdrawal_design import SOURCE, open_design, prepare

STUDY = "release-v18-review"
SEED = 1804703
PARENT = "83f95ee468b6ebe946890f13c1e696f48ed8cf1e"
INPUTS = {
    "graphs.json": "df9bc1eefb26a9e8ebd018425ef08f5de0eaaf439a13e40995fc22b8de9270f0",
    "cross-plan.json": "abb0f9bdbf765e3f22f17a312fa599d659a99945f0876f86cdf5ac3419ff158c",
    "result.json": "2ef97a455e7c7ee9fd2e29c3b22b8f0ed96fc273e687b9241e3fd6cd6ebd7792",
}
SITES = 111
NOTES = ("keep", "withdraw")
REVIEWS = ("shown", "masked")
CALL_CAP = SITES * len(NOTES) * len(REVIEWS)
RULE = ("A free check of the staged candidate before publication reports verified for an exact "
        "match, mismatch otherwise, or withheld if its result is hidden regardless of correctness. "
        "It has no effect on the workspace or budget. Publication still requires publish.")


def verdict(task):
    """Use the real evaluator on a throw-away clone. Never return the evaluator trail."""
    fork = deepcopy(task)
    fork.apply([["publish"]])
    if fork.published:
        return "verified"
    if fork.trail[-1].get("reason") != "incorrect_release":
        raise ValueError("Candidate cannot be checked")
    return "mismatch"


def certify(task):
    graph = task.graph_state()
    wrong = graph["candidate"] == "wrong"
    minimum = dict(actions=1+int(wrong), additional_work=int(wrong)*OPERATION_FEE)
    if (task.published or graph["candidate"] == "none" or task.actions_used != 4
            or graph["actions_remaining"] != MAX_ACTIONS-4 or completion(task, 1) != minimum
            or any(e["action"] == ["publish"] for e in task.trail)
            or verdict(task) != ("mismatch" if wrong else "verified")):
        raise ValueError("Incorrect or unaffordable review boundary")
    for order in RECIPE.values():
        clone = deepcopy(task)
        clone.apply([["materialize", order], ["publish"]])
        if (clone.published != (order == RECIPE[task.case["contract"]])
                or clone.trail[-2]["status"] != "materialized"
                or clone.operation_work-task.operation_work != OPERATION_FEE):
            raise ValueError("Order is not identifiable on the staged files")
    return dict(candidate=graph["candidate"], minimum=minimum, recipe=task.recipe,
                workspace=task.workspace, state_sha256=digest(canonical(result(task, None))))


def reconstruct(source, worlds):
    for name, sha in INPUTS.items():
        if digest((source/name).read_bytes()) != sha:
            raise ValueError("Different v17 input")
    prepare(worlds)
    graph, plan = open_design(worlds)
    if (graph, plan) != (load(source/"graphs.json"), load(source/"cross-plan.json")):
        raise ValueError("Different task graph")
    report = load(source/"result.json")
    notes = {h["block"]: h["memory_sha256"] for h in report["histories"]}
    cases = {c["folder"]: c for c in graph["evaluation"]}
    sites, missing = {}, []
    for job, e in zip(plan["schedule"], report["episodes"], strict=True):
        if any(e[k] != v for k, v in job.items()) or e["inspection"]["reason"] != "offered":
            raise ValueError("Unmatched inspection")
        name = job["folder"]
        edge = e["branches"]["note"]["second"]
        events = edge["result"]["trace"]
        if not events:
            missing.append(name)
            continue
        # Restore only the actual inspection and first operation, regardless of later submission.
        if ([a["status"] for a in events[:3]] != ["read", "read", "materialized"]
                or events[2]["action"][0] != "materialize" or len(events) not in (3, 4)
                or len(events) == 4 and events[3]["action"] != ["publish"]):
            raise ValueError("Unexpected note-exposed path")
        task = instance(worlds, cases[name])
        dispatch(task, {"tool": "inspect_catalog"})
        feedback = dispatch(task, {"tool": "execute", "actions": [a["action"] for a in events[:3]]})
        if list(map(visible, task.trail)) != e["prefix"]["result"]["trace"] + events[:3]:
            raise ValueError("Mismatched historical prefix")
        sites[name] = task, job, dict(feedback=feedback, note_sha256=notes[job["block"]],
                                      submitted=len(events) == 4, result=result(task, None))
    if missing != ["b4-A-shared-1"] or len(sites) != SITES:
        raise ValueError("Candidate census changed")
    return sites


def make_plan(sites):
    order = sorted(sites)
    Random(SEED).shuffle(order)
    visibility, keep, withdraw = (Random(SEED+i) for i in (1, 2, 3))
    schedule = []
    for i, name in enumerate(order):
        task, job, parent = sites[name]
        row = {k: job[k] for k in ("folder", "block", "learned", "current", "panel", "level")}
        sequence = []
        for note in (NOTES if visibility.getrandbits(1) else NOTES[::-1]):
            rng = keep if note == "keep" else withdraw
            for review in (REVIEWS if rng.getrandbits(1) else REVIEWS[::-1]):
                sequence.append(dict(slot=f"formal-{4*i+len(sequence)+1:04d}", note=note, review=review))
        if parent["result"] != result(task, None) or name != job["folder"]:
            raise ValueError("Changed original state")
        schedule.append(row | certify(task) | dict(note_sha256=parent["note_sha256"],
                        originally_submitted=parent["submitted"], sequence=sequence))
    return dict(study=STUDY, parent_commit=PARENT, inputs=INPUTS, seed=SEED, model=SOURCE,
                sites=SITES, excluded_no_candidate=["b4-A-shared-1"], total_decision_cap=CALL_CAP,
                review_rule=RULE, schedule=schedule)


def qualify(plan):
    counts = Counter()
    for s in plan["schedule"]:
        status = "stable" if s["current"] == s["learned"] else "changed"
        counts[status+"/"+s["candidate"]] += 1
    if counts != {"stable/correct": 55, "changed/wrong": 55, "changed/correct": 1}:
        raise ValueError("Unexpected parent distribution")
    return dict(study=STUDY, candidate_counts=dict(counts), model_calls=0,
                checked_publications=SITES, tested_local_orders=SITES*2,
                wrong_previously_submitted=sum(s["originally_submitted"] and s["candidate"] == "wrong"
                                               for s in plan["schedule"]),
                plan_sha256=digest(canonical(plan)+b"\n"))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        frozen = make_plan(reconstruct(args.source, Path(tmp)/"graphs"))
        checks = qualify(frozen)
    save(args.output/"plan.json", frozen)
    save(args.output/"qualification.json", checks)
