"""Acquire fresh two-order workflows, then test a single correction after an assigned prefix."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from . import relay59_design as d
from . import relay57_request as api
from .cross_model import save_same
from .relay57_trial import acquire, ask, experience, scripted
from .relay59_score import assigned_trace, enrollment, summarize
from .schedule_offers import require


def bounded_sender(send):
    attempts = 0

    def guarded(url, body, key, kind):
        nonlocal attempts
        cfg = json.loads(body)["generationConfig"]
        require(kind == "google" and len(body) <= d.BODY_BOUND and cfg["maxOutputTokens"] == 8192
                and cfg["thinkingConfig"]["thinkingLevel"] == "HIGH" and attempts < d.ATTEMPT_CAP)
        attempts += 1
        return send(url, body, key, kind)
    return guarded


def freeze(plan, histories, allocation):
    d.allowed_slots(plan)
    entries = enrollment(plan, histories)
    arms = d.assign(plan, allocation)
    requests, stripped, order = {}, {}, []
    for group, h, e in zip(plan["schedule"], histories, entries, strict=True):
        if not e["admitted"]:
            continue
        history = experience(group, h["practice"])
        for r in group["sequence"]:
            slot, relay = r["slot"], r["selected"]
            note = h["note"] if arms[slot] == "procedure" else None
            req = api.decide(slot, d.material(r, relay), history, note)
            sig = api.bare(req, r, relay, history, note)
            require(len(req.wire_bytes()) <= d.BODY_BOUND and sig == stripped.setdefault(r["scene"], sig))
            requests[slot] = req
            order.append(slot)
    hashes = {slot: {req.content["job"]["selected"]: req.sha256} for slot, req in requests.items()}
    require(len(hashes) == 2*len(stripped) == len(order) == sum(e["admitted"] for e in entries)*12)
    return requests, dict(enrollment=entries, order=order, hashes=hashes,
                          history_sha256=digest(canonical(histories)),
                          assignment_sha256=digest(canonical(allocation)))


def execute(folder, plan, adapter, allocation, *, workers=1, replay=False):
    require(type(workers) is int and workers == 1)
    slots, arms = d.allowed_slots(plan), d.assign(plan, allocation)
    if not replay:
        folder.mkdir(parents=True, exist_ok=False)

    def store(name, obj):
        path = folder / (name+".json")
        if replay:
            require(canonical(json.loads(path.read_bytes())) == canonical(obj))
        else:
            save_same(path, obj)

    audit, histories, rows = [], [], []
    seen, identities = set(), set()
    pin = None

    def once(req):
        require(req.slot in slots and req.slot not in seen and len(req.wire_bytes()) <= d.BODY_BOUND)
        before = req.sha256
        if pin is not None:
            branch = req.content["job"].get("selected", "initial")
            require(before == pin["hashes"][req.slot][branch])
        seen.add(req.slot)
        reply = adapter(req)
        require(req.sha256 == before and reply.attempts and reply.response_id
                and reply.response_id not in identities)
        identities.add(reply.response_id)
        return reply

    store("allocation", allocation)
    for group in plan["schedule"]:
        h = acquire(group, once, audit)
        store(f"history-{group['owner']}", h)
        histories.append(h)
    requests, pin = freeze(plan, histories, allocation)
    store("locked", pin)
    for group, e in zip(plan["schedule"], pin["enrollment"], strict=True):
        if not e["admitted"]:
            continue
        for r in group["sequence"]:
            outcome = assigned_trace(r, ask(once, requests[r["slot"]], audit))
            row = dict(**r, owner=group["owner"], arm=arms[r["slot"]], outcome=outcome)
            store(r["slot"], row)
            rows.append(row)
    require(pin["order"] == [r["slot"] for r in rows])
    require(len(audit) == len(seen) <= d.CAP)
    for entry in audit:
        entry.update(slots[entry["slot"]])
    return dict(study=d.STUDY, histories=histories, allocation=allocation,
                enrollment=pin["enrollment"], rows=rows), audit


def qualify(plan):
    allocation = [i % 2 for i in range(d.PAIRS)]
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)/"suite"
        report, audit = execute(folder, plan, scripted, allocation)
        repeat = execute(folder, plan, scripted, allocation, replay=True)
        require(canonical(repeat) == canonical([report, audit]))
        files = len(list(folder.glob("*.json")))
    stats = summarize(plan, report)
    require(len(audit) == d.CAP and files == 2 + d.WRITERS + 2*d.PAIRS and stats["pairs"] == d.PAIRS)
    require(stats["stop_relay_scaling"] and all(r["joint"] == 2*d.WRITERS for r in stats["cells"].values()))
    require(all(not x for x in stats["flags"].values()))
    return dict(synthetic_only=True, model_calls=0, scripted_slots=len(audit), scripted_histories=d.WRITERS,
                scripted_matched_sets=d.PAIRS, scripted_baselines=d.PAIRS, graph_reconstructions=len(report["rows"]),
                checkpoints=files, audit_sha256=digest(canonical(audit)), score_sha256=digest(canonical(stats)))
