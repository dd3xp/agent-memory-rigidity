"""New display experiment using the frozen three-pick tool and original practice mechanism."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from . import rank53_design as d
from . import pick52_request as api
from .cross_model import save_same
from .pick52_score import admissions
from .pick52_trial import acquire, bounded_sender, decide, episodes, scripted
from .rank53_score import summarize


def freeze(plan, histories, allocation):
    d.allowed_slots(plan)
    entries = admissions(plan, histories)
    arms = d.assign(plan, allocation)
    requests, stripped = {}, {}
    for g, h, entry in zip(plan["schedule"], histories, entries, strict=True):
        if not entry["admitted"]:
            continue
        history = episodes(g, h["practice"])
        for x in g["sequence"]:
            slot = x["slot"]
            note = h["note"] if arms[slot] == "procedure" else None
            job = d.job(g, x)
            req = api.submit(slot, job, history, note)
            signature = api.stripped(req, job, history, note)
            if slot in requests or signature != stripped.setdefault(x["scene"], signature):
                raise ValueError("Repeated slot or mismatched treatment")
            requests[slot] = req
    jobs = sum(e["admitted"] for e in entries)*len(d.CELLS)
    signatures = {digest(r.wire_bytes()) for r in requests.values()}
    if (len(requests) != 2*jobs or len(signatures) != 2*jobs or len(stripped) != jobs
            or len(set(stripped.values())) != jobs
            or any(len(r.wire_bytes()) > d.BODY_BOUND or r.memory for r in requests.values())):
        raise ValueError("Rank display exposures not uniquely matched")
    return requests, dict(enrollment=entries, hashes={s: r.sha256 for s, r in requests.items()},
                          order=list(requests), jobs=jobs, history_sha256=digest(canonical(histories)),
                          assignment_sha256=digest(canonical(allocation)))


def execute(folder, plan, adapter, allocation, *, workers=1, replay=False):
    if type(workers) is not int or workers != 1:
        raise ValueError("Requires a serial adapter")
    allowed = d.allowed_slots(plan)
    arms = d.assign(plan, allocation)
    if not replay:
        folder.mkdir(parents=True, exist_ok=False)

    def checkpoint(name, value):
        path = folder / name
        if replay:
            if canonical(json.loads(path.read_bytes())) != canonical(value):
                raise ValueError("Changed checkpoint")
        else:
            save_same(path, value)

    seen, identities = set(), set()

    def once(req):
        if req.slot in seen or req.slot not in allowed or req.model != d.SOURCE:
            raise ValueError("Not an unused registered slot")
        if len(req.wire_bytes()) > d.BODY_BOUND:
            raise ValueError("Oversized request")
        seen.add(req.slot)
        expected = req.sha256
        reply = adapter(req)
        if (expected != req.sha256 or not reply.attempts or not reply.response_id
                or reply.response_id in identities):
            raise ValueError("Changed input or nonunique response")
        identities.add(reply.response_id)
        return reply

    checkpoint("allocation.json", allocation)
    histories, rows, audit = [], [], []
    for g in plan["schedule"]:
        h, calls = acquire(g, once)
        checkpoint(f"history-{g['owner']}.json", h)
        histories.append(h)
        audit.extend(calls)
    requests, pin = freeze(plan, histories, allocation)
    checkpoint("locked.json", pin)
    for slot, req in requests.items():
        if req.sha256 != pin["hashes"][slot] or req.slot != slot:
            raise ValueError("Exposure changed after locking")
        meta = allowed[slot]
        row = dict(slot=slot, owner=meta["block"], arm=arms[slot], outcome=decide(once, req, audit),
                   **{k: meta[k] for k in ("width", "changed", "interior", "scene", "position")})
        checkpoint(slot+".json", row)
        rows.append(row)
    expected = [s for g in plan["schedule"] for s in g["acquisition"]] + pin["order"]
    if len(seen) != len(expected) or [c["slot"] for c in audit] != expected:
        raise ValueError("Wrong acquisition or transfer order")
    for call in audit:
        call.update(allowed[call["slot"]])
    return dict(study=d.STUDY, histories=histories, allocation=allocation,
                enrollment=pin["enrollment"], rows=rows), audit


def qualify(plan):
    allocation = [0, 1]*30
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)/"suite"
        first = execute(folder, plan, scripted, allocation)
        second = execute(folder, plan, scripted, allocation, replay=True)
        files = len(list(folder.glob("*.json")))
    report, audit = first
    scores = summarize(plan, report)
    if (first != second or files != 125 or len(audit) != d.CAP or scores["pairs"] != 60
            or scores["directional"] or scores["changed"]["numerator"] or scores["changed"]["floor"]
            or scores["changed"]["old_differences"] != [12, 12]
            or any(c["joint"] != 3 or c["paid_gap"] != 36*int(c["changed"] and c["width"] > 1)
                   or c["procedure"]["old"] != 3 or c["facts"]["optimal"] != 3 for c in scores["cells"])
            or any(p["numerator"] for p in scores["slopes"])):
        raise ValueError("Synthetic display audit failed")
    return dict(synthetic_only=True, model_calls=0, scripted_slots=len(audit), scripted_histories=3,
                scripted_matched_sets=60, scripted_baselines=60, graph_reconstructions=120,
                checkpoints=files, audit_sha256=digest(canonical(audit)), score_sha256=digest(canonical(scores)))
