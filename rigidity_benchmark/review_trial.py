"""Four independent final decisions per pre-publication state."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json

from research.build_reuse import canonical, digest
from .competitive_tools import CompetitiveRequest
from .cross_model import save_same
from .persistence_trial import partial
from .repair import decide
from .review_design import CALL_CAP, NOTES, REVIEWS, RULE, SOURCE, STUDY, make_plan, verdict
from .runner import json_reply
from .withdrawal_design import request


def key(item):
    return item["note"]+"_"+item["review"]


def make_requests(site, spec, note):
    task, job, parent = site
    if (not isinstance(note, str) or not note.strip() or digest(canonical(note)) != spec["note_sha256"]
            or parent["note_sha256"] != spec["note_sha256"] or spec["folder"] != job["folder"]):
        raise ValueError("Mismatched note or candidate owner")
    base = request(task, job, 3, "withdraw", feedback=parent["feedback"])
    if (base.content["decisions_left"] != 1 or base.content["state"]["published"]
            or base.content["historical_facts"] or base.content["current_catalog"] != task.catalog
            or base.content["actual_tool_receipts"] != task.trail
            or base.content["actual_tool_receipts"][-1]["status"] != "materialized"
            or set(base.content) & {"saved_experience", "prepublication_check"}
            or "prepublication_check" in base.content["rules"]):
        raise ValueError("Unexpected decision content")
    truth = verdict(task)
    sizes, offers = {}, {}
    for item in spec["sequence"]:
        shown = item["note"] == "keep"
        signal = truth if item["review"] == "shown" else "withheld"
        content = deepcopy(base.content)
        if shown:
            content["saved_experience"] = note
        content["rules"]["prepublication_check"] = RULE
        content["prepublication_check"] = signal
        req = CompetitiveRequest(item["slot"], SOURCE, content)
        wire = req.wire_bytes()
        body = json.loads(wire)
        part = body["contents"][0]["parts"][0]
        data = json.loads(part["text"])
        if (data.pop("prepublication_check") != signal or data["rules"].pop("prepublication_check") != RULE
                or shown and data.pop("saved_experience") != note):
            raise ValueError("Wrong intervention on wire")
        part["text"] = canonical(data).decode("utf8")
        if canonical(body) != base.wire_bytes() or sizes.setdefault(shown, len(wire)) != len(wire):
            raise ValueError("Unmatched context or unequal feedback sizes")
        offers[key(item)] = req
    if (set(offers) != {n+"_"+r for n in NOTES for r in REVIEWS}
            or len({req.payload_sha256 for req in offers.values()}) != 4):
        raise ValueError("Missing or duplicate intervention")
    return offers


def bind(sites, plan, notes):
    if make_plan(sites) != plan:
        raise ValueError("Different schedule or parents")
    locked = {}
    for spec in plan["schedule"]:
        name = spec["folder"]
        locked[name] = make_requests(sites[name], spec, notes[spec["block"], spec["learned"]])
    if len({req.slot for four in locked.values() for req in four.values()}) != CALL_CAP:
        raise ValueError("Missing or reused slot")
    return locked


def execute(root, sites, plan, notes, adapter, *, workers=1):
    if not 1 <= workers <= 4:
        raise ValueError("Unsupported worker count")
    locked = bind(sites, plan, notes)
    save_same(root/"locked.json", {k: {a: q.payload_sha256 for a, q in v.items()} for k, v in locked.items()})

    def one(spec):
        name = spec["folder"]
        task, _, parent = sites[name]
        calls, results = [], {}
        for item in spec["sequence"]:
            arm = key(item)
            req = locked[name][arm]
            fork = deepcopy(task)
            reply = adapter(req)
            state, stop = decide(fork, req, arm, lambda _: reply, calls)
            calls[-1].update(turn=3, folder=name, block=spec["block"])
            edge = partial(fork, state, stop or "decision_budget", parent["result"])
            submitted = json_reply(reply.text) if reply.status == "completed" else None
            results[arm] = dict(edge=edge, submitted=submitted)
            save_same(root/(req.slot+".json"), results[arm])
        return dict(folder=name, results=results), calls

    with ThreadPoolExecutor(max_workers=workers) as pool:
        output = list(pool.map(one, plan["schedule"]))
    calls = [c for _, batch in output for c in batch]
    ids = [c["response_id"] for c in calls if c["response_id"]]
    if (len(ids) != len(set(ids)) or [c["slot"] for c in calls] !=
            [f"formal-{i:04d}" for i in range(1, CALL_CAP+1)]):
        raise ValueError("Reused response or incomplete review")
    return dict(study=STUDY, sites=[r for r, _ in output]), calls
