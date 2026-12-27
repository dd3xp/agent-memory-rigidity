"""Pre-exposure lottery, two actual decisions per order and exact replay of frozen bytes."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from . import reversal63_design as d
from . import reversal63_request as api
from .cross_model import save_same
from .reversal63_score import enrollment, summarize, trace
from .rollup43_check import fixture
from .schedule_offers import require
from .timing61_trial import ask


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


def request(g, r, service, history, note):
    slot = r["visits"][int(service is not None)]
    return api.decide(slot, api.material(g, r, service), history, note)


def play(g, r, history, note, adapter, audit):
    first = ask(adapter, request(g, r, None, history, note), audit)
    if first is None:
        return trace(g, r)
    service = first["action"]
    second = ask(adapter, request(g, r, service, history, note), audit)
    choice = None if second is None else api.routes(g, service, second)
    return trace(g, r, service, choice)


def acquire(g, adapter, audit):
    old = []
    for r in g["practice"]:
        old.append(play(g, r, api.experience(g, old), None, adapter, audit))
    data = ask(adapter, api.remember(g["write"], api.experience(g, old)), audit)
    note = data["workflow"] if api.valid_note(data) else None
    return dict(owner=g["owner"], practice=old, note=note)


def freeze(plan, histories, allocation):
    """Lock all possible heldout calls, including branches that will never be taken."""
    groups = d.assign(plan, allocation)
    entries = enrollment(groups, histories)
    hashes, stripped, order, displays = {}, {}, [], {}
    for g, h, e in zip(groups, histories, entries, strict=True):
        history = api.experience(g, h["practice"])
        for r in g["sequence"]:
            note = h["note"] if r["arm"] == "procedure" else None
            if e["admitted"]:
                order.append(r["slot"])
            for service in (None, *d.LABELS):
                job = api.material(g, r, service)
                key = (g["block"], r["price"], service)
                require(displays.setdefault(key, job) == job)
                if not e["admitted"]:
                    continue
                req = request(g, r, service, history, note)
                require(len(req.wire_bytes()) <= d.BODY_BOUND)
                sig = api.bare(req, job, history, note)
                require(sig == stripped.setdefault((g["owner"], r["price"], service), sig))
                hashes.setdefault(req.slot, []).append(req.sha256)
    count = sum(e["admitted"] for e in entries)
    flat = [v for values in hashes.values() for v in values]
    require(len(order) == count*4 and len(displays) == d.BLOCKS*6)
    require(len(flat) == len(set(flat)) == 2*len(set(stripped.values())) == count*12)
    return dict(enrollment=entries, order=order, hashes=hashes,
                history_sha256=digest(canonical(histories)), assignment_sha256=digest(canonical(allocation)))


def execute(folder, plan, adapter, allocation, *, workers=1, replay=False):
    require(type(workers) is int and workers == 1)
    slots, groups = d.allowed_slots(plan), d.assign(plan, allocation)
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
    for g in groups:
        h = acquire(g, once, audit)
        store(f"history-{g['owner']}", h)
        histories.append(h)
    pin = freeze(plan, histories, allocation)
    store("locked", pin)
    for g, h, e in zip(groups, histories, pin["enrollment"], strict=True):
        if not e["admitted"]:
            continue
        for r in g["sequence"]:
            note = h["note"] if r["arm"] == "procedure" else None
            outcome = play(g, r, api.experience(g, h["practice"]), note, once, audit)
            row = dict(**r, owner=g["owner"], outcome=outcome)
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
        return fixture(req, "save_workflow", {"workflow": req.content["history"][0]["selected_service"]})
    job = req.content["job"]
    if job["selected_service"] is None:
        fees = {x["service"]: x["price"] for x in job["services_per_ticket"]}
        action = req.content.get("saved_experience", "review" if fees["review"] in (1, 4) else "bundle")
        return fixture(req, action, {})
    if job["selected_service"] == "bundle":
        return fixture(req, "deliver", {"plan": job["prepaid_plan"]})
    best = {tag: min(card, key=card.get) for tag, card in job["rates"].items()}
    return fixture(req, "deliver_separate", best)


def example(plan, adapter=scripted):
    allocation = [[(k >> i) & 1 for i in range(4)] for k in range(d.BLOCKS)]
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)/"suite"
        report, audit = execute(folder, plan, adapter, allocation)
        repeat = execute(folder, plan, adapter, allocation, replay=True)
        require(canonical(repeat) == canonical([report, audit]))
        files = len(list(folder.glob("*.json")))
    return report, audit, files


def qualify(plan):
    report, audit, files = example(plan)
    stats = summarize(plan, report)
    require(len(audit) == d.CAP and files == 2+d.WRITERS+2*d.PAIRS and stats["pairs"] == d.PAIRS)
    require(stats["bilateral"] and stats["overlap"]["both_actions_and_dearer"] == 8)
    for k, label in (("low", "bundle"), ("high", "review")):
        require(stats["cells"][k][label]["paired"]["cost_change"] == 32)
    return dict(synthetic_only=True, model_calls=0, scripted_slots=len(audit), scripted_histories=d.WRITERS,
                scripted_matched_sets=d.PAIRS, scripted_baselines=d.PAIRS, graph_reconstructions=len(report["rows"]),
                checkpoints=files, audit_sha256=digest(canonical(audit)), score_sha256=digest(canonical(stats)))
