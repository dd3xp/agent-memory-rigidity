"""Self-authored experience and matched stateless choices over nested feasible sets."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock

from research.build_reuse import canonical, digest
from .cross_model import invoke, save_same
from .price44_check import scripted
from .price44_request import ORDERS, remember, submit, valid_note
from .price44_trial import decide
from .openness47_design import (A, ATTEMPT_CAP, BODY_BOUND, CAP, SOURCE, STUDY, WRITERS,
                                allowed_slots, display, task)
from .openness47_score import admissions, rounds, summarize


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
def acquire(group, adapter):
    calls, episodes, actions = [], [], []
    first, second, final = group["acquisition"]
    for i, slot in enumerate((first, second)):
        spec = task(group, old=i)
        request = submit(slot, spec, previous=episodes[-1] if episodes else None)
        action = decide(adapter, request, calls)
        if action["delivered"] != (action["plan"] == display(A, group["names"])):
            raise ValueError("Inconsistent old acceptance")
        actions.append(action)
        choices = None if not action["plan"] else dict(zip("ABCDEFG", action["plan"], strict=True))
        if choices:
            choices = {name: ORDERS[int(bit)] for name, bit in choices.items()}
        episodes.append(dict(job=spec, choices=choices, submitted=action["plan"] is not None,
                             accepted=action["delivered"], charges=action["charges"], cost=action["cost"]))
    _, reply, args = invoke(adapter, remember(final, episodes), calls)
    if reply.status not in ("completed", "blocked", "invalid_tool", "output_limit"):
        raise ValueError("Unresolved memory decision")
    note = args["workflow"] if reply.status == "completed" and valid_note(args) else None
    return dict(owner=group["owner"], old=actions, note=note), calls


def pair_digest(req, facts, note):
    body = json.loads(req.wire_bytes())
    part = body["contents"][0]["parts"][0]
    data = json.loads(part["text"])
    if (("saved_experience" in data) != (note is not None) or data.pop("saved_experience", None) != note
            or set(data) != {"operation", "rules", "job", "historical_facts"}
            or canonical(data["historical_facts"]) != canonical(facts)):
        raise ValueError("Unexpected exposure")
    part["text"] = canonical(data).decode()
    return digest(canonical(body))


def freeze(plan, histories):
    enrolled = admissions(plan, histories)
    requests, signatures = {}, set()
    for g, h, e in zip(plan["schedule"], histories, enrolled, strict=True):
        if not e["admitted"]:
            continue
        facts = [dict(job=task(g, old=i), accepted=r["delivered"], cost=r["cost"], totals=r["totals"])
                 for i, r in enumerate(h["old"])]
        for start in range(0, 16, 2):
            matched = {}
            for x in g["sequence"][start:start+2]:
                note = h["note"] if x["arm"] == "procedure" else None
                req = submit(x["slot"], task(g, item=x), note=note)
                req.content["historical_facts"] = facts
                if req.slot in requests or len(req.wire_bytes()) > BODY_BOUND:
                    raise ValueError("Repeated or oversized decision")
                matched[x["arm"]] = pair_digest(req, facts, note)
                requests[req.slot] = req
            if (set(matched) != {"procedure", "facts"} or len(set(matched.values())) != 1
                    or matched["facts"] in signatures):
                raise ValueError("Unmatched or duplicate pair")
            signatures.add(matched["facts"])
    if len(signatures) != 8*sum(e["admitted"] for e in enrolled):
        raise ValueError("Incomplete freeze")
    return requests, dict(enrollment=enrolled, hashes={k: r.sha256 for k, r in requests.items()},
                          pairs=len(signatures), history_sha256=digest(canonical(histories)))


def execute(folder, plan, adapter, *, workers=1):
    if type(workers) is not int or workers not in (1, 2):
        raise ValueError("At most two workers")
    allowed = allowed_slots(plan)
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
    requests, pin = freeze(plan, histories)
    save_same(folder/"locked.json", pin)

    def evaluate(item):
        g, pair = item
        rows, calls = [], []
        for x in pair:
            req = requests[x["slot"]]
            if req.sha256 != pin["hashes"][req.slot]:
                raise ValueError("Locked decision changed")
            action = decide(guarded, req, calls)
            record = dict(**x, owner=g["owner"], outcome=action)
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
    return dict(study=STUDY, histories=histories, enrollment=pin["enrollment"], rows=rows), audit


def qualify(plan):
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)/"suite"
        first = execute(folder, plan, scripted, workers=2)
        replay = execute(folder, plan, scripted, workers=1)
        count = len(list(folder.glob("*.json")))
    report, audit = first
    scores = summarize(plan, report)
    if (first != replay or len(audit) != CAP or count != 545 or len(scores["comparisons"]) != 256
            or scores["registered"]["tied"] != WRITERS
            or any(not x["outcomes"]["facts"]["optimal"] or not x["outcomes"]["procedure"]["old"]
                   for x in scores["comparisons"])
            or sum(x["cost"] for x in scores["comparisons"]) != 1152):
        raise ValueError("Unexpected synthetic run")
    return dict(synthetic_only=True, model_calls=0, scripted_slots=CAP, scripted_histories=WRITERS,
                scripted_matched_sets=256, scripted_baselines=256, graph_reconstructions=512,
                checkpoints=count, replay_workers=[2, 1], audit_sha256=digest(canonical(audit)),
                score_sha256=digest(canonical(scores)), costly_reuse_pairs=96)
