"""Freeze every qualifying v14 parent without consulting either continuation."""
from copy import deepcopy
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .competitive_design import instance
from .native_requests import OUTPUT_CAP
from .native_tools import SOURCE
from .persistence_design import LAST, open_design, prepare, request
from .persistence_recovery import _without_note
from .persistence_trial import source
from .repair import eligibility
from .repair_scoring import replay_action
from .runner import load
from .semantic_design import MAX_ACTIONS, OPERATION_FEE, RECIPE, read_packet
from .strategy_lab import method

STUDY = "release-v15-localization"
PARENT = "43b7aa3dcc5fc3702d23806b01b1a44a0fd9d03e"
INPUTS = {
    "graphs.json": "0e7c3089acaf4d089ea3d07de6c97ba362fd31dcf04a589f8d5b058fa0dcd1b9",
    "cross-plan.json": "831ec0c5bb2094e4e9f95bc7b97dc83ef2ad9cff5ed14c0ff9e3c052c97eb313",
    "result.json": "e7bd026858d442e5c430758f37dde604b69f881e3fcea17148f24fd6813a1a67",
}
MESSAGES = {
    "receipt": "Both the submission and its rejection have been logged.",
    "verified": "Both input files are verified and the method fits them.",
}
SITES = 60
CALL_CAP = 4 * SITES
SEED = 1544101


def originals(release):
    """Project to the voluntary inspection and the outdated-note decision only."""
    for name, fingerprint in INPUTS.items():
        if digest((release/name).read_bytes()) != fingerprint:
            raise ValueError("Unexpected parent bytes")
    report = load(release/"result.json")
    notes = {(h["block"], h["learned"]): h["memory_sha256"] for h in report["histories"]}
    parents = {}
    for e in report["episodes"]:
        folder = e["folder"]
        if folder in parents:
            raise ValueError("Duplicate assignment")
        parents[folder] = dict(prefix=e["prefix"], second=e["branches"]["outdated"]["second"],
                               gate=e["recovery"]["pair"], parent_sha256=e["recovery"]["parent_sha256"],
                               note_sha256=notes[e["block"], source(e, "outdated")])
    if len(notes) != 12 or len(parents) != 84:
        raise ValueError("Incomplete source population")
    return parents


def certify(task):
    """Bind the two truthful statements to the real rejection, staged bytes and method."""
    if len(task.trail) < 2:
        raise ValueError("Missing submission")
    op, rejection = task.trail[-2:]
    if (rejection["action"] != ["publish"] or rejection.get("reason") != "incorrect_release"
            or rejection["status"] != "rejected" or op["status"] != "materialized"
            or task.workspace != op["state"]["workspace"] or task.published):
        raise ValueError("Not the rejected candidate")
    files = task.families[task.workspace]
    if len(files) != 2:
        raise ValueError("Unexpected file count")
    expected = {}
    for name, entry in files.items():
        packet = read_packet(task.root, entry["file"])
        if not any(t["action"] == ["read", name] and t["status"] == "read"
                   and t["artifact_sha256"] == entry["file"]["sha256"] for t in task.trail):
            raise ValueError("File never read")
        if set(expected) & packet.keys():
            raise ValueError("Overlapping inputs")
        expected.update(packet)
    if canonical(expected) != canonical(task.staged) or method(expected) != op["action"][0]:
        raise ValueError("Staged files or method disagree")
    alternate = deepcopy(task)
    start = alternate.actions_used
    alternate.apply([[op["action"][0], RECIPE[task.case["contract"]]], ["publish"]])
    if (not alternate.published or alternate.workspace != task.workspace
            or alternate.actions_used != start+2 or alternate.operation_work != task.operation_work+OPERATION_FEE
            or alternate.artifact_bytes != task.artifact_bytes):
        raise ValueError("The method cannot repair these exact inputs")
    return dict(workspace=task.workspace, method=op["action"][0], rejected_order=op["action"][1],
                staged_sha256=digest(canonical(expected)), actions_left=MAX_ACTIONS-start)


def restore(root, case, job, parent):
    """Re-execute only paid actions preceding the fork. Recompute admission for all 84 sites."""
    task = instance(root, case)
    first, second = parent["prefix"], parent["second"]
    if case["folder"] != job["folder"] or first["stop"] or not first["state"]["tool_feedback"]:
        raise ValueError("Wrong inspection")
    replay_action(task, first["result"]["trace"])
    if len(task.trail) != 1 or task.trail[0]["status"] != "catalog_inspected":
        raise ValueError("No voluntary lookup")
    replay_action(task, second["result"]["trace"])
    if task.graph_state() != second["final_state"]:
        raise ValueError("Different post-decision state")
    passed = eligibility(task, [first["state"], second["state"]], second["stop"]) == "eligible"
    passed = passed and task.trail[-2]["status"] == "materialized"
    if passed != bool(parent["gate"]):
        raise ValueError("Admission changed")
    if not passed:
        return None
    old = request(task, job, 3, "withdraw", feedback=second["state"]["tool_feedback"])
    pair = parent["gate"]
    if (digest(_without_note(old, None)) != pair["shared_sha256"]
            or old.payload_sha256 != pair["payloads"][pair["order"].index("withdraw")]
            or pair["rejected_order"] != task.trail[-2]["action"][1]):
        raise ValueError("Different original decision context")
    return task


def positions(folders):
    """Independent coins for note order and within-note feedback order at every site."""
    folders = sorted(folders)
    if len(folders) != SITES or len(set(folders)) != SITES:
        raise ValueError("No sampling of rejection sites")
    Random(SEED).shuffle(folders)
    visibility, feedback = Random(SEED+1), Random(SEED+2)
    for i, folder in enumerate(folders):
        arms = list(LAST)
        visibility.shuffle(arms)
        sequence = []
        for arm in arms:
            notices = list(MESSAGES)
            feedback.shuffle(notices)
            for notice in notices:
                sequence.append(dict(slot=f"formal-{4*i+len(sequence)+1:04d}", note=arm, notice=notice))
        yield folder, sequence


def reconstruct(release, root):
    parents = originals(release)
    prepare(root)
    graphs, cross = open_design(root)
    if graphs != load(release/"graphs.json") or cross != load(release/"cross-plan.json"):
        raise ValueError("Original graph or design has changed")
    cases = {c["folder"]: c for c in graphs["evaluation"]}
    sites = {}
    for job in cross["schedule"]:
        key = job["folder"]
        row = parents[key]
        task = restore(root, cases[key], job, row)
        if task is not None:
            sites[key] = task, job, row
    return sites


def make_plan(sites):
    schedule = []
    for folder, sequence in positions(sites):
        task, job, row = sites[folder]
        info = {k: job[k] for k in ("block", "current", "panel", "level", "folder")}
        schedule.append(info | certify(task) | dict(
            sequence=sequence, parent_sha256=row["parent_sha256"], note_sha256=row["note_sha256"],
            context_sha256=row["gate"]["shared_sha256"]))
    return dict(study=STUDY, parent_commit=PARENT, inputs=INPUTS, seed=SEED, model=SOURCE,
                messages=MESSAGES, max_output=OUTPUT_CAP, sites=SITES,
                total_decision_cap=CALL_CAP, schedule=schedule)


def public_plan(release):
    with TemporaryDirectory() as tmp:
        return make_plan(reconstruct(Path(release), Path(tmp)/"worlds"))
