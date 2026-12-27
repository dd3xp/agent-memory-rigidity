"""Sequential execution of previously unrequested slots only."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .cross_model import save_same
from .distant49_design import BODY_BOUND, assign
from .distant49_score import admissions, rounds
from .distant49_trial import acquire, decide, freeze, scripted
from .distant49b_design import (ATTEMPT_CAP, CAP, CARRIED, FRESH, HISTORIES, SOURCE,
                                STUDY, allowed_slots, restricted)
from .distant49b_score import summarize


def bounded_sender(send):
    count = 0

    def guarded(url, body, key, kind):
        nonlocal count
        config = json.loads(body)["generationConfig"]
        if (kind != "google" or len(body) > BODY_BOUND or config["maxOutputTokens"] != 8192
                or config["thinkingConfig"]["thinkingLevel"] != "HIGH"):
            raise ValueError("Unregistered request")
        if count >= ATTEMPT_CAP:
            raise RuntimeError("Physical cap reached")
        count += 1
        return send(url, body, key, kind)

    return guarded


def execute(folder, plan, adapter, allocation, *, prior):
    allowed = allowed_slots(plan)
    schedule = restricted(plan)
    groups = schedule["schedule"]
    histories = list(prior)
    admissions({"schedule": groups[:CARRIED]}, histories)
    arms = assign(schedule, allocation)
    save_same(folder/"allocation.json", allocation)
    for h in histories:
        save_same(folder/f"history-{h['owner']}.json", h)
    ids, seen, audit = set(), set(), []

    def guarded(req):
        if req.slot not in allowed or req.slot in seen or req.model != SOURCE:
            raise ValueError("Outside the unsent portion of the roster")
        seen.add(req.slot)
        expected = req.sha256
        if len(req.wire_bytes()) > BODY_BOUND:
            raise ValueError("Oversized call")
        reply = adapter(req)
        if (req.sha256 != expected or not reply.attempts or not reply.response_id
                or reply.response_id in ids):
            raise ValueError("Unbound or duplicate outcome")
        ids.add(reply.response_id)
        return reply

    for g in groups[CARRIED:]:
        history, calls = acquire(g, guarded)
        save_same(folder/f"history-{g['owner']}.json", history)
        histories.append(history)
        audit.extend(calls)
    requests, pin = freeze(schedule, histories, allocation)
    save_same(folder/"locked.json", pin)
    rows = []
    for turn in rounds(schedule, pin["enrollment"]):
        for g, pair in turn:
            for x in pair:
                req = requests[x["slot"]]
                if req.sha256 != pin["hashes"][req.slot]:
                    raise ValueError("Locked decision changed")
                outcome = decide(guarded, req, audit)
                record = dict(**x, owner=g["owner"], arm=arms[req.slot], outcome=outcome)
                save_same(folder/(req.slot+".json"), record)
                rows.append(record)
    if (seen != {c["slot"] for c in audit} or len(audit) != len(seen)
            or len(rows) != len(requests) or len(rows)+3*FRESH != len(audit)):
        raise ValueError("Incomplete decision evidence")
    for call in audit:
        call.update(allowed[call["slot"]])
    return dict(study=STUDY, histories=histories, allocation=allocation,
                enrollment=pin["enrollment"], rows=rows), audit


def qualify(plan):
    allocation = [0, 1]*96
    prior = [acquire(g, scripted)[0] for g in plan["schedule"][:CARRIED]]
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)/"suite"
        first = execute(folder, plan, scripted, allocation, prior=prior)
        replay = execute(folder, plan, scripted, allocation, prior=prior)
        count = len(list(folder.glob("*.json")))
    report, audit = first
    scores = summarize(plan, report)
    pairs = scores["pairs"]
    if (first != replay or len(audit) != CAP or count != 376 or len(pairs) != 176
            or scores["registered"] is not None
            or any(not p["facts"]["optimal"] or not p["procedure"]["old"]
                   or p["cost"] != 12*int(p["changed"]) or p["old_cost"] != p["cost"] for p in pairs)):
        raise ValueError("Unexpected matched reconstruction")
    return dict(synthetic_only=True, model_calls=0, scripted_slots=CAP, scripted_histories=HISTORIES,
                scripted_carried=CARRIED, scripted_fresh=FRESH, scripted_matched_sets=len(pairs),
                scripted_baselines=len(pairs), graph_reconstructions=2*len(pairs), checkpoints=count,
                replay_workers=[1, 1], audit_sha256=digest(canonical(audit)), score_sha256=digest(canonical(scores)))
