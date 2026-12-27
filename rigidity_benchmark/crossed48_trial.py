"""Two independent acquisitions, then four workflow exposures and one common control per job."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock

from research.build_reuse import canonical, digest
from .cross_model import save_same
from .crossed48_design import (ATTEMPT_CAP, BODY_BOUND, CAP, SOURCE, STUDY, WRITERS,
                              allowed_slots, assign, authors, job, wide)
from .crossed48_score import admissions, rounds, summarize
from .openness47_trial import acquire, pair_digest
from .price44_check import scripted
from .price44_request import submit
from .price44_trial import decide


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

def freeze(plan, histories, allocation):
    enrolled = admissions(plan, histories)
    arms = assign(plan, allocation)
    requests, signatures = {}, set()
    for turn in rounds(plan, enrolled):
        for g, items in turn:
            start = 2*(g["owner"]-1)
            left, right = histories[start:start+2]
            notes = dict(left=left["note"], right=right["note"], facts=None)
            facts = [dict(job=wide.task(g, old=i), accepted=r["delivered"], cost=r["cost"], totals=r["totals"])
                     for i, r in enumerate(left["old"])]
            base, hashes = set(), {}
            for x in items:
                arm = arms[x["slot"]]
                req = submit(x["slot"], job(g, x), note=notes[arm])
                req.content["historical_facts"] = facts
                if req.slot in requests or len(req.wire_bytes()) > BODY_BOUND:
                    raise ValueError("Repeated slot or oversized request")
                base.add(pair_digest(req, facts, notes[arm]))
                if hashes.setdefault(arm, req.sha256) != req.sha256:
                    raise ValueError("Duplicate condition drift")
                requests[req.slot] = req
            if (len(base) != 1 or signatures & base or set(hashes) != set(notes)
                    or len(set(hashes.values())) != len(set(notes.values()))):
                raise ValueError("Mismatched exposure or repeated task")
            signatures.update(base)
    if len(signatures) != 8*sum(e["admitted"] for e in enrolled):
        raise ValueError("Incomplete assignment")
    return requests, dict(enrollment=enrolled, hashes={k: r.sha256 for k, r in requests.items()},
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

    learned = run(learn, list(authors(plan)))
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


def qualify(plan):
    allocation = [j % 30 for j in range(80)]
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)/"suite"
        first = execute(folder, plan, scripted, allocation, workers=2)
        replay = execute(folder, plan, scripted, allocation, workers=1)
        count = len(list(folder.glob("*.json")))
    report, audit = first
    scores = summarize(plan, report)
    groups = scores["groups"]
    if (first != replay or len(audit) != CAP or count != 422 or len(groups) != 40
            or scores["registered"] is not None or not all(g["sham"] for g in groups)
            or any(not job["facts"][0]["optimal"] or
                   not all(x["old"] and x["delivered"] for x in job["left"]+job["right"])
                   for g in groups for job in g["jobs"])):
        raise ValueError("Unexpected synthetic replay")
    return dict(synthetic_only=True, model_calls=0, scripted_slots=CAP, scripted_histories=WRITERS,
                scripted_matched_sets=80, scripted_baselines=80, graph_reconstructions=400,
                checkpoints=count, replay_workers=[2, 1], audit_sha256=digest(canonical(audit)),
                score_sha256=digest(canonical(scores)))
