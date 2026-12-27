"""Acquire with v61 and freeze all assigned continuations before any test job."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from . import advance62_design as d
from . import advance62_request as api
from .advance62_score import enrollment, summarize, trace
from .cross_model import save_same
from .rollup43_check import fixture
from .schedule_offers import require
from .timing61_trial import acquire, ask, bounded_sender, experience
from .timing61_trial import scripted as practice_reply


def play(g, r, history, note, adapter, audit):
    steps = api.opening(r)
    while len(steps) < 3:
        req = api.request(g, r, steps, history, note)
        value = ask(adapter, req, audit)
        if value is None:
            break
        steps += (api.base.step_for(g, steps, value),)
    return trace(r, steps)


def freeze(plan, histories, allocation):
    """Compare serialized requests after stripping only the unedited procedure."""
    d.allowed_slots(plan)
    entries = enrollment(plan, histories)
    arms = d.assign(plan, allocation)
    hashes, stripped, order = {}, {}, []
    for g, h, e in zip(plan["schedule"], histories, entries, strict=True):
        api.matched_jobs(g)
        if not e["admitted"]:
            continue
        history = experience(g, h["practice"])
        for r in g["sequence"]:
            note = h["note"] if arms[r["slot"]] == "procedure" else None
            order.append(r["slot"])
            for prefix in api.prefixes(r):
                req = api.request(g, r, prefix, history, note)
                require(len(req.wire_bytes()) <= d.BODY_BOUND)
                sig = api.base.bare(req, api.material(g, r, prefix), history, note)
                require(sig == stripped.setdefault((r["scene"], prefix), sig))
                hashes.setdefault(req.slot, []).append(req.sha256)
    count = sum(e["admitted"] for e in entries)
    flat = [value for values in hashes.values() for value in values]
    require(len(order) == count*len(d.CELLS)*2)
    require(len(flat) == len(set(flat)) == 2*len(set(stripped.values())) == count*30)
    return dict(enrollment=entries, order=order, hashes=hashes,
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
            require(before in pin["hashes"][req.slot])
        seen.add(req.slot)
        reply = adapter(req)
        require(req.sha256 == before and reply.attempts and reply.response_id
                and reply.response_id not in identities)
        identities.add(reply.response_id)
        return reply

    store("allocation", allocation)
    for g in plan["schedule"]:
        h = acquire(g, once, audit)
        store(f"history-{g['owner']}", h)
        histories.append(h)
    pin = freeze(plan, histories, allocation)
    store("locked", pin)
    for g, h, e in zip(plan["schedule"], histories, pin["enrollment"], strict=True):
        if not e["admitted"]:
            continue
        for r in g["sequence"]:
            note = h["note"] if arms[r["slot"]] == "procedure" else None
            outcome = play(g, r, experience(g, h["practice"]), note, once, audit)
            row = dict(**r, owner=g["owner"], arm=arms[r["slot"]], outcome=outcome)
            store(r["slot"], row)
            rows.append(row)
    require(pin["order"] == [r["slot"] for r in rows])
    require(len(audit) == len(seen) <= d.CAP)
    for entry in audit:
        entry.update(slots[entry["slot"]])
    return dict(study=d.STUDY, histories=histories, allocation=allocation,
                enrollment=pin["enrollment"], rows=rows), audit


def scripted(req):
    if req.memory or not req.content["job"]["preassigned_stage"]:
        return practice_reply(req)
    job = req.content["job"]
    staged = job["recorded"][0]["by_sheet"]["blue"]
    old = next(k for k, v in req.content["history"][0]["original"]["rates"]["blue"].items() if v == 34)
    if "waive" in req.actions():
        skip = job["returned_if_changed"] == 4 or ("saved_experience" in req.content and old == staged)
        return fixture(req, "waive" if skip else "inspect", {})
    if "deliver" in req.actions():
        return fixture(req, "deliver", dict(plan=staged))
    best = {tag: (staged if min(card.values()) == 34 else min(card, key=card.get))
            for tag, card in job["rates"].items()}
    return fixture(req, "deliver_separate", best)


def qualify(plan):
    allocation = [i % 2 for i in range(d.PAIRS)]
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)/"suite"
        report, audit = execute(folder, plan, scripted, allocation)
        repeat = execute(folder, plan, scripted, allocation, replay=True)
        require(canonical(repeat) == canonical([report, audit]))
        files = len(list(folder.glob("*.json")))
    stats = summarize(plan, report)
    require(len(audit) == d.CAP and files == 2+d.WRITERS+2*d.PAIRS and stats["pairs"] == d.PAIRS)
    require(all(stats["screens"].values()))
    for k, v in stats["cells"].items():
        require(v["pairs"]["joint_gap"] == (32 if k in ("A4", "B4") else 0))
    return dict(synthetic_only=True, model_calls=0, scripted_slots=len(audit), scripted_histories=d.WRITERS,
                scripted_matched_sets=d.PAIRS, scripted_baselines=d.PAIRS, graph_reconstructions=len(report["rows"]),
                checkpoints=files, audit_sha256=digest(canonical(audit)), score_sha256=digest(canonical(stats)))
