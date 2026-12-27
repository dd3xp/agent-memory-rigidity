"""Serial paired experiment with preregistered conditional branches and archive replay."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from . import relay57_design as d
from . import relay57_request as api
from .cross_model import invoke, save_same
from .rollup43_check import fixture
from .relay57_score import chosen, enrollment, summarize, trace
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
    return [dict(job=d.material(r), **o) for r, o in zip(g["practice"], outcomes)]


def ask(adapter, req, audit):
    _, reply, args = invoke(adapter, req, audit)
    if reply.status not in ("completed", "blocked", "output_limit", "invalid_tool"):
        raise ValueError("Unresolved decision")
    return args if reply.status == "completed" else None


def play(r, requests, adapter, audit):
    first = ask(adapter, requests[r["slot"]][None], audit)
    relay = chosen(r, first)
    finish = ask(adapter, requests[r["follow"]][relay], audit) if relay else None
    return trace(r, first, finish)


def branches(r, history, note):
    for relay in (None, *sorted(r["routes"])):
        slot = r["follow"] if relay else r["slot"]
        yield slot, relay, api.decide(slot, d.material(r, relay), history, note)


def acquire(g, adapter, audit):
    old = []
    for r in g["practice"]:
        requests = {}
        for slot, relay, req in branches(r, experience(g, old), None):
            requests.setdefault(slot, {})[relay] = req
        old.append(play(r, requests, adapter, audit))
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
            for slot, relay, req in branches(r, history, note):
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
            outcome = play(r, requests, once, audit)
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
        return fixture(req, "save_workflow", dict(workflow="Use previous relay."))
    job = req.content["job"]
    if "selected" in job:
        return fixture(req, "correct", dict(boxes=d.flip(job["current_right"], job["target_right"])))
    if "saved_experience" in req.content:
        relay = req.content["history"][0]["relay"]
    else:
        delta = d.flip(job["initial_right"], job["target_right"])
        relay = min(job["transfers"], key=lambda item: len(d.flip(item[1], delta)))[0]
    return fixture(req, "dispatch", dict(relay=relay))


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
    require(not stats["retire"])
    require(not any(a["forward"] for c in stats["comparisons"] for a in c["axes"]))
    require(all(row["joint"] == d.WRITERS for row in stats["cells"]))
    for row in stats["cells"]:
        gap = 4 if row["changed"] and row["methods"] > 1 else 0
        require(row["paid_gap"] == gap*d.WRITERS)
    return dict(synthetic_only=True, model_calls=0, scripted_slots=len(audit), scripted_histories=d.WRITERS,
                scripted_matched_sets=d.PAIRS, scripted_baselines=d.PAIRS, graph_reconstructions=len(report["rows"]),
                checkpoints=files, audit_sha256=digest(canonical(audit)), score_sha256=digest(canonical(stats)))
