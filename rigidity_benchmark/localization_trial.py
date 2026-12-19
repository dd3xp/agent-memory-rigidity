"""Apply a single verified feedback field and fork four independent last decisions."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json

from research.build_reuse import canonical, digest
from .competitive_tools import CompetitiveRequest
from .cross_model import save_same
from .localization_design import CALL_CAP, MESSAGES, SOURCE, STUDY, make_plan
from .persistence_design import request
from .persistence_recovery import _without_note
from .persistence_trial import partial, source
from .repair import decide


def key(row):
    return row["note"] + "_" + row["notice"]


def make_requests(site, spec, note):
    """Verify the original rejection and both original model inputs before adding the field."""
    task, job, row = site
    parent = row["second"]
    actual = partial(task, parent["state"], None, row["prefix"]["result"])
    if (spec["folder"] != job["folder"] or spec["parent_sha256"] != digest(canonical(actual))
            or digest(canonical(note)) != spec["note_sha256"] or not note):
        raise ValueError("Missing or mismatched parent or note")
    pair = row["gate"]
    originals = {}
    for arm in ("keep", "withdraw"):
        shown = note if arm == "keep" else None
        req = request(task, job, 3, arm, note=shown, feedback=parent["state"]["tool_feedback"])
        if (pair["payloads"][pair["order"].index(arm)] != req.payload_sha256
                or digest(_without_note(req, shown)) != spec["context_sha256"]
                or "rejection_notice" in req.content or req.content["decisions_left"] != 1):
            raise ValueError("Original wire input differs")
        originals[arm] = req
    requests = {}
    sizes = {}
    for item in spec["sequence"]:
        base = originals[item["note"]]
        text = MESSAGES[item["notice"]]
        data = deepcopy(base.content) | {"rejection_notice": text}
        req = CompetitiveRequest(item["slot"], SOURCE, data)
        wire = req.wire_bytes()
        body = json.loads(wire)
        part = body["contents"][0]["parts"][0]
        payload = json.loads(part["text"])
        if payload.pop("rejection_notice") != text:
            raise ValueError("Wrong active control")
        part["text"] = canonical(payload).decode("utf8")
        if (canonical(body) != base.wire_bytes()
                or sizes.setdefault(item["note"], len(wire)) != len(wire)):
            raise ValueError("Unexpected change on wire")
        requests[key(item)] = req
    if (len(requests) != 4 or len({r.payload_sha256 for r in requests.values()}) != 4
            or len({r.slot for r in requests.values()}) != 4):
        raise ValueError("Four unique randomized decisions required")
    return requests


def bind(sites, plan, notes):
    """Lock every request before the first model call. No additional branch at run time."""
    if make_plan(sites) != plan:
        raise ValueError("Assignment or certification differs")
    locked = {}
    for spec in plan["schedule"]:
        folder = spec["folder"]
        site = sites[folder]
        note = notes[spec["block"], source(site[1], "outdated")]
        locked[folder] = make_requests(site, spec, note)
    if len({r.slot for jobs in locked.values() for r in jobs.values()}) != CALL_CAP:
        raise ValueError("Missing unique position")
    return locked


def execute(root, sites, plan, notes, adapter, *, workers=1):
    """Run each site serially, optionally processing different sites concurrently."""
    if not 1 <= workers <= 4:
        raise ValueError("Unsupported worker count")
    locked = bind(sites, plan, notes)
    manifest = {folder: {name: req.payload_sha256 for name, req in rows.items()}
                for folder, rows in locked.items()}
    save_same(root/"locked.json", manifest)

    def one(spec):
        folder = spec["folder"]
        task, _, row = sites[folder]
        calls = []
        results = {}
        for item in spec["sequence"]:
            arm = key(item)
            req = locked[folder][arm]
            fork = deepcopy(task)
            state, stop = decide(fork, req, arm, adapter, calls)
            calls[-1].update(turn=3, folder=folder, block=spec["block"])
            results[arm] = partial(fork, state, stop or "decision_budget", row["second"]["result"])
            save_same(root/(req.slot + ".json"), results[arm])
        return dict(folder=folder, results=results), calls

    with ThreadPoolExecutor(max_workers=workers) as pool:
        output = list(pool.map(one, plan["schedule"]))
    calls = [c for _, entries in output for c in entries]
    if [r["slot"] for r in calls] != [f"formal-{i:04d}" for i in range(1, CALL_CAP+1)]:
        raise ValueError("Missing or repeated response")
    return dict(study=STUDY, sites=[site for site, _ in output]), calls
