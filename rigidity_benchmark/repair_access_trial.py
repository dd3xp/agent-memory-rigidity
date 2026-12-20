"""Issue independent suffix decisions on identical parents with two repair permissions."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json

from research.build_reuse import canonical, digest
from .competitive_tools import CompetitiveRequest
from .cross_model import save_same
from .persistence_design import request
from .persistence_recovery import _without_note
from .persistence_trial import partial, source
from .repair import decide
from .repair_access_design import (
    ACCESS, CALL_CAP, NOTES, RULE, SOURCE, STUDY, make_plan, permissions, restrict_reads,
)
from .runner import json_reply


def key(item):
    return item["note"]+"_"+item["access"]


def make_requests(site, spec, note):
    task, job, parent = site
    second = parent["second"]
    prior = partial(task, second["state"], None, parent["prefix"]["result"])
    if (job["folder"] != spec["folder"] or spec["parent_sha256"] != digest(canonical(prior))
            or not note or spec["note_sha256"] != digest(canonical(note))):
        raise ValueError("Different accepted parent or workflow")
    pair = parent["gate"]
    originals = {}
    for visibility in NOTES:
        shown = note if visibility == "keep" else None
        base = request(task, job, 3, visibility, note=shown, feedback=second["state"]["tool_feedback"])
        if (base.payload_sha256 != pair["payloads"][pair["order"].index(visibility)]
                or digest(_without_note(base, shown)) != spec["context_sha256"]
                or set(base.content) & {"read_permissions", "rejection_notice"}
                or "repair_access" in base.content["rules"] or base.content["decisions_left"] != 1):
            raise ValueError("Different pre-intervention request")
        originals[visibility] = base

    requests = {}
    sizes = {}
    for item in spec["sequence"]:
        visibility, mode = item["note"], item["access"]
        base = originals[visibility]
        mask = permissions(task, mode)
        if mask != spec["permissions"][mode]:
            raise ValueError("Wrong access assignment")
        data = deepcopy(base.content)
        data["rules"]["repair_access"] = RULE
        data["read_permissions"] = mask
        req = CompetitiveRequest(item["slot"], SOURCE, data)
        wire = req.wire_bytes()
        body = json.loads(wire)
        part = body["contents"][0]["parts"][0]
        displayed = json.loads(part["text"])
        if displayed.pop("read_permissions") != mask or displayed["rules"].pop("repair_access") != RULE:
            raise ValueError("Permission mismatch on the wire")
        part["text"] = canonical(displayed).decode("utf8")
        if (canonical(body) != base.wire_bytes() or sizes.setdefault(visibility, len(wire)) != len(wire)):
            raise ValueError("Different information or byte length")
        requests[key(item)] = req
    if (set(requests) != {n+"_"+a for n in NOTES for a in ACCESS}
            or len({r.payload_sha256 for r in requests.values()}) != 4):
        raise ValueError("Missing or duplicate interventions")
    return requests


def bind(sites, plan, notes):
    if make_plan(sites) != plan:
        raise ValueError("Damaged schedule")
    locked = {}
    for spec in plan["schedule"]:
        folder = spec["folder"]
        site = sites[folder]
        note = notes[spec["block"], source(site[1], "outdated")]
        locked[folder] = make_requests(site, spec, note)
    requests = [q for items in locked.values() for q in items.values()]
    if len({q.slot for q in requests}) != CALL_CAP:
        raise ValueError("Inconsistent slot count")
    return locked


def execute(root, sites, plan, notes, adapter, *, workers=1):
    """Only the adapter can make calls. Preserve even commands cut off by a refused read."""
    if not 1 <= workers <= 4:
        raise ValueError("Unsupported worker count")
    locked = bind(sites, plan, notes)
    save_same(root/"locked.json", {f: {a: q.payload_sha256 for a, q in arms.items()}
                                   for f, arms in locked.items()})

    def one(spec):
        folder = spec["folder"]
        task, _, parent = sites[folder]
        calls, results = [], {}
        for item in spec["sequence"]:
            arm = key(item)
            req = locked[folder][arm]
            fork = restrict_reads(task, item["access"])
            reply = adapter(req)
            state, stop = decide(fork, req, arm, lambda _: reply, calls)
            calls[-1].update(turn=3, folder=folder, block=spec["block"])
            submitted = json_reply(reply.text) if reply.status == "completed" else None
            edge = partial(fork, state, stop or "decision_budget", parent["second"]["result"])
            results[arm] = dict(edge=edge, submitted=submitted)
            save_same(root/(req.slot+".json"), results[arm])
        return dict(folder=folder, results=results), calls

    with ThreadPoolExecutor(max_workers=workers) as pool:
        output = list(pool.map(one, plan["schedule"]))
    calls = [c for _, actions in output for c in actions]
    if [c["slot"] for c in calls] != [f"formal-{i:04d}" for i in range(1, CALL_CAP+1)]:
        raise ValueError("Missing decision")
    return dict(study=STUDY, sites=[r for r, _ in output]), calls
