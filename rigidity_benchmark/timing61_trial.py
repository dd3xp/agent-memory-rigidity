"""Serial paired experiment with preregistered inspection states and archive replay."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from . import timing61_design as d
from . import timing61_request as api
from .cross_model import invoke, save_same
from .rollup43_check import fixture
from .timing61_score import enrollment, summarize, trace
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
        feedback.append(dict(original=api.material(g, r, ()),
                             events=[api.event(g, step) for step in o["steps"]],
                             delivered=o["delivered"], paid_total=sum(o["paid"])))
    return feedback


def ask(adapter, req, audit):
    _, reply, args = invoke(adapter, req, audit)
    if reply.status not in ("completed", "blocked", "output_limit", "invalid_tool"):
        raise ValueError("Unresolved decision")
    return args if reply.status == "completed" else None


def request(g, r, prefix, history, note):
    slot = r["visits"][len(prefix)-len(d.initial(r))]
    return api.decide(slot, api.material(g, r, prefix), history, note)


def play(g, r, history, note, adapter, audit):
    steps = api.opening(r)
    while len(steps) < 3:
        value = ask(adapter, request(g, r, steps, history, note), audit)
        if value is None:
            break
        steps += (api.step_for(g, steps, value),)
    return trace(r, steps)


def acquire(g, adapter, audit):
    old = []
    for r in g["practice"]:
        old.append(play(g, r, experience(g, old), None, adapter, audit))
    data = ask(adapter, api.remember(g["write"], experience(g, old)), audit)
    note = data["workflow"] if api.valid_note(data) else None
    return dict(owner=g["owner"], practice=old, note=note)


def freeze(plan, histories, allocation):
    """Hash both branches at every legal public state before opening any held-out job."""
    d.allowed_slots(plan)
    entries = enrollment(plan, histories)
    arms = d.assign(plan, allocation)
    hashes, stripped, order = {}, {}, []
    for g, h, e in zip(plan["schedule"], histories, entries, strict=True):
        if not e["admitted"]:
            continue
        history = experience(g, h["practice"])
        for r in g["sequence"]:
            note = h["note"] if arms[r["slot"]] == "procedure" else None
            order.append(r["slot"])
            for prefix in api.prefixes(r):
                req = request(g, r, prefix, history, note)
                require(len(req.wire_bytes()) <= d.BODY_BOUND)
                sig = api.bare(req, api.material(g, r, prefix), history, note)
                require(sig == stripped.setdefault((r["scene"], prefix), sig))
                hashes.setdefault(req.slot, []).append(req.sha256)
    count = sum(e["admitted"] for e in entries)
    flat = [value for values in hashes.values() for value in values]
    require(len(order) == count*len(d.CELLS)*2)
    require(len(flat) == len(set(flat)) == 2*len(set(stripped.values())) == count*372)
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
    """Exercise both chronologies, late recovery, and avoiding an uneconomic check."""
    if req.memory:
        return fixture(req, "save_workflow", dict(workflow="Stage the previous plan first."))
    j = req.content["job"]
    sheets = j["rates"]
    standing = next(k for k, v in sheets["blue"].items() if v == 34)
    best = {tag: min(rates, key=rates.get) for tag, rates in sheets.items()}
    old = "saved_experience" in req.content
    actions = req.actions()
    if "stage" in actions:
        if len(set(best.values())) == 2 and not old:
            return fixture(req, "inspect", {})
        return fixture(req, "stage", dict(plan=standing))
    if "waive" in actions:
        if len(set(best.values())) == 2 and j["returned_if_changed"] == 10 and not old:
            return fixture(req, "inspect", {})
        return fixture(req, "waive", {})
    if "deliver" in actions:
        return fixture(req, "deliver", dict(plan=standing))
    return fixture(req, actions[0], best)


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
    require(stats["timing_screen"] and stats["cost_screen"])
    require(stats["screenings"]["free"]["costs"]["net"] == 16*d.WRITERS)
    require(stats["screenings"]["assigned"]["costs"]["net"] == 4*d.WRITERS)
    return dict(synthetic_only=True, model_calls=0, scripted_slots=len(audit), scripted_histories=d.WRITERS,
                scripted_matched_sets=d.PAIRS, scripted_baselines=d.PAIRS, graph_reconstructions=len(report["rows"]),
                checkpoints=files, audit_sha256=digest(canonical(audit)), score_sha256=digest(canonical(stats)))
