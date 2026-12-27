"""Three component orders, private random assignment and locked exposure pairs."""
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from . import pick52_design as design
from . import pick52_request as api
from .cross_model import invoke, save_same
from .pick52_score import admissions, summarize
from .rollup43_check import fixture


def bounded_sender(send):
    count = 0

    def guarded(url, body, key, kind):
        nonlocal count
        config = json.loads(body)["generationConfig"]
        if (kind != "google" or len(body) > design.BODY_BOUND or config["maxOutputTokens"] != 8192
                or config["thinkingConfig"]["thinkingLevel"] != "HIGH"):
            raise ValueError("Unregistered transfer settings")
        if count >= design.ATTEMPT_CAP:
            raise RuntimeError("Physical cap reached")
        count += 1
        return send(url, body, key, kind)

    return guarded


def decide(adapter, req, calls):
    _, reply, args = invoke(adapter, req, calls)
    return api.apply(req, reply, args)


def episodes(g, practice):
    return [dict(job=j, **action) for j, action in zip(g["old"], practice)]


def acquire(group, adapter):
    calls, actions = [], []
    first, second, final = group["acquisition"]
    for i, slot in enumerate((first, second)):
        request = api.submit(slot, group["old"][i], episodes(group, actions))
        actions.append(decide(adapter, request, calls))
    _, reply, args = invoke(adapter, api.remember(final, episodes(group, actions)), calls)
    api.require_terminal(reply)
    note = args["workflow"] if reply.status == "completed" and api.valid_note(args) else None
    return dict(owner=group["owner"], practice=actions, note=note), calls


def freeze(plan, histories, allocation):
    design.allowed_slots(plan)
    entries = admissions(plan, histories)
    arms = design.assign(plan, allocation)
    requests, bases, wires = {}, {}, set()
    for g, history, entry in zip(plan["schedule"], histories, entries, strict=True):
        if not entry["admitted"]:
            continue
        facts = episodes(g, history["practice"])
        for x in g["sequence"]:
            slot = x["slot"]
            note = history["note"] if arms[slot] == "procedure" else None
            spec = design.job(g, x)
            req = api.submit(slot, spec, facts, note)
            bare = api.stripped(req, spec, facts, note)
            key = g["owner"], x["scene"]
            signature = digest(req.wire_bytes())
            if (slot in requests or signature in wires or len(req.wire_bytes()) > design.BODY_BOUND
                    or bare != bases.setdefault(key, bare)):
                raise ValueError("Repeated, oversized or unmatched exposure")
            wires.add(signature)
            requests[slot] = req
    if (len(bases) != len(set(bases.values())) or len(bases) != len(design.CELLS)*sum(e["admitted"] for e in entries)
            or len(requests) != 2*len(bases)):
        raise ValueError("Mismatched exposure count")
    return requests, dict(enrollment=entries, hashes={s: r.sha256 for s, r in requests.items()},
                          order=list(requests), jobs=len(bases), history_sha256=digest(canonical(histories)),
                          assignment_sha256=digest(canonical(allocation)))


def execute(folder, plan, adapter, allocation, *, workers=1, replay=False):
    if type(workers) is not int or workers != 1:
        raise ValueError("Exactly one worker")
    allowed = design.allowed_slots(plan)
    arms = design.assign(plan, allocation)
    if not replay:
        folder.mkdir(parents=True, exist_ok=False)

    def checkpoint(name, obj):
        path = folder/name
        if replay:
            if canonical(json.loads(path.read_bytes())) != canonical(obj):
                raise ValueError("Checkpoint mismatch")
        else:
            save_same(path, obj)

    seen, identities = set(), set()

    def guarded(req):
        if req.slot not in allowed or req.slot in seen or req.model != design.SOURCE:
            raise ValueError("Unregistered or repeated decision")
        seen.add(req.slot)
        expected = req.sha256
        if len(req.wire_bytes()) > design.BODY_BOUND:
            raise ValueError("Oversized request")
        reply = adapter(req)
        if (req.sha256 != expected or not reply.attempts or not reply.response_id
                or reply.response_id in identities):
            raise ValueError("Invalid or duplicated response identity")
        identities.add(reply.response_id)
        return reply

    checkpoint("allocation.json", allocation)
    histories, rows, audit = [], [], []
    for g in plan["schedule"]:
        history, calls = acquire(g, guarded)
        checkpoint(f"history-{g['owner']}.json", history)
        histories.append(history)
        audit.extend(calls)
    requests, pin = freeze(plan, histories, allocation)
    checkpoint("locked.json", pin)
    for s, req in requests.items():
        if req.sha256 != pin["hashes"][s] or req.slot != s or req.memory:
            raise ValueError("Frozen exposure changed")
        action = decide(guarded, req, audit)
        meta = allowed[s]
        record = dict(slot=s, owner=meta["block"], arm=arms[s], outcome=action,
                      **{k: meta[k] for k in ("width", "changed", "many", "scene", "position")})
        checkpoint(s+".json", record)
        rows.append(record)
    if (len(seen) != len(audit) or len(audit) != 3*design.WRITERS + len(rows)
            or [c["slot"] for c in audit] != [s for g in plan["schedule"] for s in g["acquisition"]]+pin["order"]):
        raise ValueError("Incomplete acquisition or transfer")
    for call in audit:
        call.update(allowed[call["slot"]])
    return dict(study=design.STUDY, histories=histories, allocation=allocation,
                enrollment=pin["enrollment"], rows=rows), audit


def scripted(req):
    """Synthetic choices only. Copy on note exposure and exhaustively optimize otherwise."""
    if req.memory:
        return fixture(req, "save_workflow", dict(workflow="Repeat the first selection."))
    if "saved_experience" in req.content:
        return fixture(req, "submit_order", req.content["history"][0]["choices"])
    job = req.content["job"]
    options = product(*(job["options"][k] for k in design.GROUPS))
    _, best = min((sum(r[2] for r in p), tuple(r[0] for r in p))
                  for p in options if abs(sum(r[1] for r in p)) <= job["max_abs_error"])
    return fixture(req, "submit_order", dict(zip(design.GROUPS, best, strict=True)))


def qualify(plan):
    allocation = [0, 1]*30
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)/"suite"
        first = execute(folder, plan, scripted, allocation)
        second = execute(folder, plan, scripted, allocation, replay=True)
        count = len(list(folder.glob("*.json")))
    report, audit = first
    scores = summarize(plan, report)
    if (first != second or count != 125 or len(audit) != design.CAP or scores["pairs"] != 60
            or scores["gate"] or scores["coverage"] or scores["matched"] != 24
            or any(p["joint"] != 3 or p["paid_gap"] != 36*int(p["changed"] and p["width"] > 1)
                   or p["procedure"]["old"] != 3 or p["facts"]["optimal"] != 3 for p in scores["cells"])
            or any(p["numerator"] for p in scores["slopes"])):
        raise ValueError("Synthetic factorial audit failed")
    return dict(synthetic_only=True, model_calls=0, scripted_slots=len(audit), scripted_histories=3,
                scripted_matched_sets=60, scripted_baselines=60, graph_reconstructions=120,
                checkpoints=count, audit_sha256=digest(canonical(audit)), score_sha256=digest(canonical(scores)))
