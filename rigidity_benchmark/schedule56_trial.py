"""Serial paired experiment with preregistered conditional branches and archive replay."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from . import schedule56_design as d
from . import schedule56_request as api
from .cross_model import invoke, save_same
from .rollup43_check import fixture
from .schedule56_score import enrollment, summarize, trace
from .schedule_offers import require


def bounded_sender(send):
    count = 0

    def guarded(url, body, key, kind):
        nonlocal count
        cfg = json.loads(body)["generationConfig"]
        require(kind == "google" and len(body) <= d.BODY_BOUND and cfg["maxOutputTokens"] == 8192
                and cfg["thinkingConfig"]["thinkingLevel"] == "HIGH" and count < d.ATTEMPT_CAP)
        count += 1
        return send(url, body, key, kind)
    return guarded


def experience(g, outcomes):
    feedback = []
    for r, o in zip(g["practice"], outcomes):
        row = dict(job=d.material(d.market(r), g["labels"]), **o)
        if o["first"] == dict(action="lookup"):
            row["viewed"] = d.material(d.market(r), g["labels"], True)
        feedback.append(row)
    return feedback


def ask(adapter, req, audit):
    _, reply, args = invoke(adapter, req, audit)
    if reply.status not in ("completed", "blocked", "output_limit", "invalid_tool"):
        raise ValueError("Unresolved decision")
    return args if reply.status == "completed" else None


def play(g, r, requests, adapter, audit):
    first = ask(adapter, requests[r["slot"]], audit)
    finish = None
    if first == dict(action="lookup"):
        require(r["follow"] is not None)
        finish = ask(adapter, requests[r["follow"]], audit)
    return trace(d.market(r), g["labels"], first, finish)


def branches(g, r, history, note):
    return {slot: api.decide(slot, d.material(d.market(r), g["labels"], after), history, note)
            for after, slot in ((False, r["slot"]), (True, r["follow"])) if slot}


def acquire(g, adapter, audit):
    old = []
    for r in g["practice"]:
        requests = branches(g, r, experience(g, old), None)
        old.append(play(g, r, requests, adapter, audit))
    data = ask(adapter, api.remember(g["write"], experience(g, old)), audit)
    note = data["workflow"] if api.valid_note(data) else None
    return dict(owner=g["owner"], practice=old, note=note)


def freeze(plan, histories, allocation):
    d.allowed_slots(plan)
    entries = enrollment(plan, histories)
    arms = d.assign(plan, allocation)
    requests, stripped, order = {}, {}, []
    for g, h, e in zip(plan["schedule"], histories, entries, strict=True):
        if not e["admitted"]:
            continue
        history = experience(g, h["practice"])
        for r in g["sequence"]:
            note = h["note"] if arms[r["slot"]] == "procedure" else None
            order.append(r["slot"])
            for slot, req in branches(g, r, history, note).items():
                after = slot == r["follow"]
                sig = api.bare(req, d.market(r), g["labels"], after, history, note)
                require(slot not in requests and len(req.wire_bytes()) <= d.BODY_BOUND)
                require(sig == stripped.setdefault((r["scene"], after), sig))
                requests[slot] = req
    hashes = {s: r.sha256 for s, r in requests.items()}
    require(len(requests) == len(set(hashes.values())) == 2*len(set(stripped.values())))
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
            require(before == pin["hashes"][req.slot])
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
    requests, pin = freeze(plan, histories, allocation)
    store("locked", pin)
    for g, e in zip(plan["schedule"], pin["enrollment"], strict=True):
        if not e["admitted"]:
            continue
        for r in g["sequence"]:
            outcome = play(g, r, requests, once, audit)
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
    if req.memory:
        return fixture(req, "save_workflow", dict(workflow="Use standing."))
    if "lookup" in req.actions():
        return fixture(req, "lookup", {})
    if "book_alternative" in req.actions() and "saved_experience" not in req.content:
        rate = req.content["job"]["alternatives_by_rate"][0][0]
        return fixture(req, "book_alternative", dict(rate=rate, ordinal=1))
    return fixture(req, "book_standing", {})


def qualify(plan):
    allocation = [i % 2 for i in range(d.PAIRS)]
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)/"suite"
        report, audit = execute(folder, plan, scripted, allocation)
        repeat = execute(folder, plan, scripted, allocation, replay=True)
        require(canonical(repeat) == canonical([report, audit]))
        files = len(list(folder.glob("*.json")))
    stats = summarize(plan, report)
    require(len(audit) == d.CAP and files == 5+2*d.PAIRS and stats["pairs"] == d.PAIRS)
    require(not stats["retire"] and stats["comparisons"][1]["recurrence"])
    require(not any(a["forward"] for c in stats["comparisons"] for a in c["axes"]))
    require(all(row["joint"] == d.WRITERS for row in stats["cells"]))
    for row in stats["cells"]:
        require(row["initial_gap"] == row["surprise_gap"] == 0)
        if row["start"] == "sale" and row["changed"]:
            require(row["work_gap"] == 4*d.WRITERS)
    return dict(synthetic_only=True, model_calls=0, scripted_slots=len(audit), scripted_histories=d.WRITERS,
                scripted_matched_sets=d.PAIRS, scripted_baselines=d.PAIRS, graph_reconstructions=len(report["rows"]),
                checkpoints=files, audit_sha256=digest(canonical(audit)), score_sha256=digest(canonical(stats)))
