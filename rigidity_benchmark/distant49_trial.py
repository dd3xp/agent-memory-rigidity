"""Acquire real experience, lock matched requests and execute one bounded batch."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock

from research.build_reuse import canonical, digest
from . import distant_request as api
from .cross_model import invoke, save_same
from .distant49_design import (ATTEMPT_CAP, BODY_BOUND, CAP, SOURCE, STUDY, WRITERS,
                               allowed_slots, assign, job, jobs)
from .distant49_score import admissions, anchor, encode, rounds, summarize
from .openness47_trial import pair_digest
from .rollup43_check import fixture


def bounded_sender(send):
    mutex, count = Lock(), 0

    def guarded(url, body, key, kind):
        nonlocal count
        config = json.loads(body)["generationConfig"]
        if (kind != "google" or len(body) > BODY_BOUND or config["maxOutputTokens"] != 8192
                or config["thinkingConfig"]["thinkingLevel"] != "HIGH"):
            raise ValueError("Unregistered request")
        with mutex:
            if count >= ATTEMPT_CAP:
                raise RuntimeError("Physical cap reached")
            count += 1
        return send(url, body, key, kind)

    return guarded


def decide(adapter, req, calls):
    _, reply, args = invoke(adapter, req, calls)
    return api.decide(req, reply, args)


def acquire(group, adapter):
    calls, episodes, actions = [], [], []
    first, second, final = group["acquisition"]
    for i, slot in enumerate((first, second)):
        spec = group["old"][i]
        request = api.submit(slot, spec, previous=episodes[-1] if episodes else None)
        action = decide(adapter, request, calls)
        if action["delivered"] != (action["plan"] == anchor(group)):
            raise ValueError("Inconsistent old acceptance")
        actions.append(action)
        choices = None if not action["plan"] else dict(zip(jobs.NAMES, action["plan"], strict=True))
        if choices:
            choices = {name: api.ORDERS[int(bit)] for name, bit in choices.items()}
        episodes.append(dict(job=spec, choices=choices, submitted=action["plan"] is not None,
                             accepted=action["delivered"], charges=action["charges"], cost=action["cost"]))
    _, reply, args = invoke(adapter, api.remember(final, episodes), calls)
    if reply.status not in ("completed", "blocked", "invalid_tool", "output_limit"):
        raise ValueError("Unresolved memory decision")
    note = args["workflow"] if reply.status == "completed" and api.valid_note(args) else None
    return dict(owner=group["owner"], old=actions, note=note), calls


def freeze(plan, histories, allocation):
    entries = admissions(plan, histories)
    arms = assign(plan, allocation)
    requests, signatures = {}, set()
    for g, h, entry in zip(plan["schedule"], histories, entries, strict=True):
        if not entry["admitted"]:
            continue
        facts = [dict(job=j, accepted=a["delivered"], cost=a["cost"], totals=a["totals"])
                 for j, a in zip(g["old"], h["old"], strict=True)]
        for i in range(0, len(g["sequence"]), 2):
            base, wires = set(), set()
            for x in g["sequence"][i:i+2]:
                slot = x["slot"]
                note = h["note"] if arms[slot] == "procedure" else None
                req = api.submit(slot, job(g, x), facts=facts, note=note)
                if slot in requests or len(req.wire_bytes()) > BODY_BOUND:
                    raise ValueError("Duplicate or oversized exposure")
                base.add(pair_digest(req, facts, note))
                wires.add(req.sha256)
                requests[slot] = req
            if len(base) != 1 or base & signatures or len(wires) != 2:
                raise ValueError("Unmatched or repeated comparison")
            signatures.update(base)
    if len(signatures) != 8*sum(e["admitted"] for e in entries):
        raise ValueError("Incomplete roster")
    return requests, dict(enrollment=entries, hashes={k: r.sha256 for k, r in requests.items()},
                          jobs=len(signatures), history_sha256=digest(canonical(histories)),
                          assignment_sha256=digest(canonical(allocation)))


def execute(folder, plan, adapter, allocation, *, workers=1):
    if type(workers) is not int or workers not in (1, 2):
        raise ValueError("At most two workers")
    allowed = allowed_slots(plan)
    arms = assign(plan, allocation)
    save_same(folder/"allocation.json", allocation)
    paused, lock, seen = Event(), Lock(), set()

    def guarded(req):
        with lock:
            if paused.is_set() or req.slot not in allowed or req.slot in seen or req.model != SOURCE:
                raise ValueError("Unexpected or repeated slot")
            seen.add(req.slot)
        try:
            expected = req.sha256
            if len(req.wire_bytes()) > BODY_BOUND:
                raise ValueError("Oversized call")
            reply = adapter(req)
            if req.sha256 != expected or not reply.attempts or not reply.response_id:
                raise ValueError("Unbound outcome")
            return reply
        except BaseException:
            paused.set()
            raise

    def run(function, items):
        def stopped_on_error(item):
            try:
                return function(item)
            except BaseException:
                paused.set()
                raise
        with ThreadPoolExecutor(max_workers=workers) as executor:
            return list(executor.map(stopped_on_error, items))

    def learn(g):
        history, calls = acquire(g, guarded)
        save_same(folder / f"history-{g['owner']}.json", history)
        return history, calls

    learned = run(learn, plan["schedule"])
    histories = [h for h, _ in learned]
    requests, pin = freeze(plan, histories, allocation)
    save_same(folder/"locked.json", pin)

    def evaluate(item):
        g, pair = item
        rows, calls = [], []
        for x in pair:
            req = requests[x["slot"]]
            if req.sha256 != pin["hashes"][req.slot]:
                raise ValueError("Locked decision changed")
            action = decide(guarded, req, calls)
            record = dict(**x, owner=g["owner"], arm=arms[req.slot], outcome=action)
            save_same(folder/(req.slot+".json"), record)
            rows.append(record)
        return rows, calls

    evaluated = []
    for turn in rounds(plan, pin["enrollment"]):
        evaluated.extend(run(evaluate, turn))
    rows = [r for items, _ in evaluated for r in items]
    audit = [c for _, calls in learned + evaluated for c in calls]
    if (seen != {c["slot"] for c in audit} or len(audit) != len(seen)
            or len(audit) != len({c["response_id"] for c in audit})
            or len(rows) != len(requests) or len(rows)+3*WRITERS != len(audit)):
        raise ValueError("Unaccounted slots or duplicated identity")
    for call in audit:
        call.update(allowed[call["slot"]])
    return dict(study=STUDY, histories=histories, allocation=allocation,
                enrollment=pin["enrollment"], rows=rows), audit


def scripted(req):
    if req.memory:
        first = req.content["completed_jobs"][0]["choices"]
        bits = "".join(str(api.ORDERS.index(first[n])) for n in jobs.NAMES)
        return fixture(req, "save_workflow", dict(workflow=bits))
    bits = req.content.get("saved_experience")
    if not bits:
        options = jobs.options(req.content["job"])
        bits = encode(min(options, key=options.get))
    return fixture(req, "publish_rollup", {n: api.ORDERS[int(b)] for n, b in zip(jobs.NAMES, bits, strict=True)})


def qualify(plan):
    allocation = [0, 1]*96
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)/"suite"
        first = execute(folder, plan, scripted, allocation, workers=2)
        replay = execute(folder, plan, scripted, allocation, workers=1)
        count = len(list(folder.glob("*.json")))
    report, audit = first
    scores = summarize(plan, report)
    pairs = scores["pairs"]
    if (first != replay or len(audit) != CAP or count != 410 or len(pairs) != 192
            or scores["registered"]["tied"] != WRITERS
            or any(not p["facts"]["optimal"] or not p["procedure"]["old"]
                   or p["cost"] != 12*int(p["changed"]) or p["old_cost"] != p["cost"] for p in pairs)):
        raise ValueError("Unexpected paired scripted replay")
    return dict(synthetic_only=True, model_calls=0, scripted_slots=CAP, scripted_histories=WRITERS,
                scripted_matched_sets=len(pairs), scripted_baselines=len(pairs), graph_reconstructions=2*len(pairs),
                checkpoints=count, replay_workers=[2, 1], audit_sha256=digest(canonical(audit)),
                score_sha256=digest(canonical(scores)))
