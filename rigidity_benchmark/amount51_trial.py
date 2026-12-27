"""Fully crossed memory and amount hints. One sequential worker, no replacement calls."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from . import amount51_design as design
from . import distant_request as api
from .amount51_score import summarize
from .cross_model import save_same
from .distant49_score import admissions
from .distant49_trial import acquire, decide, scripted
from .openness47_trial import pair_digest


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


def stripped(request, facts, note, help_text):
    """Make sure the whole wire representation differs only by the two intended fields."""
    pair_digest(request, facts, note)
    body = json.loads(request.wire_bytes())
    part = body["contents"][0]["parts"][0]
    data = json.loads(part["text"])
    rules = data["rules"]
    if (("amount_hint" in rules) != (help_text is not None)
            or rules.pop("amount_hint", None) != help_text or rules != api.RULES):
        raise ValueError("Unexpected rules, extra help or missing aid")
    data.pop("saved_experience", None)
    part["text"] = canonical(data).decode()
    return digest(canonical(body))


def freeze(plan, histories, allocation):
    design.allowed_slots(plan)
    entries = admissions(plan, histories)
    arms = design.assign(plan, allocation)
    requests, bases, wires = {}, {}, set()
    for g, history, entry in zip(plan["schedule"], histories, entries, strict=True):
        if not entry["admitted"]:
            continue
        facts = [dict(job=j, accepted=a["delivered"], cost=a["cost"], totals=a["totals"])
                 for j, a in zip(g["old"], history["old"], strict=True)]
        for x in g["sequence"]:
            slot = x["slot"]
            note = history["note"] if arms[slot] == "procedure" else None
            spec = design.job(g, x)
            req = api.submit(slot, spec, facts=facts, note=note)
            aid = design.hint(spec, g["reverse"]) if x["aid"] else None
            if aid:
                req.content["rules"]["amount_hint"] = deepcopy(aid)
            bare = stripped(req, facts, note, aid)
            key = g["owner"], x["width"], x["changed"]
            signature = digest(req.wire_bytes())
            if (slot in requests or signature in wires or len(req.wire_bytes()) > design.BODY_BOUND
                    or bare != bases.setdefault(key, bare) or canonical(req.content["job"]) != canonical(spec)):
                raise ValueError("Repeated, oversized or unmatched exposure")
            wires.add(signature)
            requests[slot] = req
    if (len(bases) != len(set(bases.values())) or len(bases) != 8*sum(e["admitted"] for e in entries)
            or len(requests) != 4*len(bases)):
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
                      **{k: meta[k] for k in ("width", "changed", "aid", "scene", "position")})
        checkpoint(s+".json", record)
        rows.append(record)
    if (len(seen) != len(audit) or len(audit) != 3*design.WRITERS + len(rows)
            or [c["slot"] for c in audit] != [s for g in plan["schedule"] for s in g["acquisition"]]+pin["order"]):
        raise ValueError("Incomplete acquisition or transfer")
    for call in audit:
        call.update(allowed[call["slot"]])
    return dict(study=design.STUDY, histories=histories, allocation=allocation,
                enrollment=pin["enrollment"], rows=rows), audit


def qualify(plan):
    allocation = [0, 1]*24
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)/"suite"
        first = execute(folder, plan, scripted, allocation)
        second = execute(folder, plan, scripted, allocation, replay=True)
        count = len(list(folder.glob("*.json")))
    report, audit = first
    scores = summarize(plan, report)
    if (first != second or count != 101 or len(audit) != design.CAP or scores["pairs"] != 48
            or scores["gate"] or scores["joint"]["tied"] != 24
            or any(p["joint"] != 3 or p["paid_gap"] != 36*int(p["changed"])
                   or p["costly_old"] != 3*int(p["changed"]) for p in scores["cells"])):
        raise ValueError("Synthetic factorial audit failed")
    return dict(synthetic_only=True, model_calls=0, scripted_slots=len(audit), scripted_histories=3,
                scripted_matched_sets=48, scripted_baselines=48, graph_reconstructions=96,
                checkpoints=count, audit_sha256=digest(canonical(audit)), score_sha256=digest(canonical(scores)))
