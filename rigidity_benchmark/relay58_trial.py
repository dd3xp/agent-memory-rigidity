"""Run matched menu orders and preassigned correction trials without shared test history."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from . import relay58_design as d
from . import relay57_request as api
from .cross_model import save_same
from .relay57_trial import acquire, ask, bounded_sender, branches, experience, play, scripted
from .relay58_score import assigned_trace, enrollment, summarize
from .schedule_offers import require


def decisions(row, history, note):
    if not row["assigned"]:
        yield from branches(row, history, note)
        return
    relay, = row["routes"]
    slot = row["slot"]
    yield slot, relay, api.decide(slot, d.material(row, relay), history, note)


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
            note = h["note"] if arms[r["slot"]] == "procedure" else None
            order.append(r["slot"])
            for slot, relay, req in decisions(r, history, note):
                sig = api.bare(req, r, relay, history, note)
                options = requests.setdefault(slot, {})
                require(relay not in options and len(req.wire_bytes()) <= d.BODY_BOUND)
                require(sig == stripped.setdefault((r["scene"], relay), sig))
                options[relay] = req
    hashes = {s: {k or "initial": req.sha256 for k, req in opts.items()} for s, opts in requests.items()}
    require(sum(map(len, hashes.values())) == 2*len(stripped))
    require(len(order) == sum(e["admitted"] for e in entries)*len(d.CELLS)*2)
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
            if r["assigned"]:
                req, = requests[r["slot"]].values()
                outcome = assigned_trace(r, ask(once, req, audit))
            else:
                outcome = play(r, requests, once, audit)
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
    require(stats["stop_counts"] and all(row["joint"] == d.WRITERS for row in stats["cells"]))
    for row in stats["cells"]:
        gap = 2 if row["changed"] and row["methods"] > 1 else 0
        require(row["paid_gap"] == gap*d.WRITERS)
    return dict(synthetic_only=True, model_calls=0, scripted_slots=len(audit), scripted_histories=d.WRITERS,
                scripted_matched_sets=d.PAIRS, scripted_baselines=d.PAIRS, graph_reconstructions=len(report["rows"]),
                checkpoints=files, audit_sha256=digest(canonical(audit)), score_sha256=digest(canonical(stats)))
