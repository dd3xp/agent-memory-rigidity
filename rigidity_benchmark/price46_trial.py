"""Dual acquisition, common immutable assignment and no interaction across evaluation arms."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock

from research.build_reuse import canonical, digest
from .cross_model import invoke, save_same
from .price44_check import scripted
from .price44_request import ORDERS, fingerprint, remember, submit, valid_note
from .price44_trial import decide
from .price46_design import ARMS, BODY_BOUND, CAP, SOURCE, STUDY, allowed_slots, blocks, prior, task
from .price46_score import admissions, rounds, summarize


def acquire(group, block, writer, adapter):
    calls, episodes, actions = [], [], []
    first, second, final = writer["slots"]
    for i, slot in enumerate((first, second)):
        spec = task(block, group, writer=writer["arm"], old=i)
        request = submit(slot, spec, previous=episodes[-1] if episodes else None)
        action = decide(adapter, request, calls)
        if action["delivered"] != (action["plan"] == prior(block, group, writer["arm"])):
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
    return dict(owner=group["owner"], arm=writer["arm"], old=actions, note=note), calls


def freeze(plan, pool, histories):
    enrollment = admissions(plan, pool, histories)
    notes = {(h["owner"], h["arm"]): h["note"] for h in histories}
    requests, triples = {}, {}
    for turn in rounds(plan, enrollment):
        for g, items in turn:
            owner = g["owner"]
            for x in items:
                note = None if x["arm"] == "off" else notes[owner, x["arm"]]
                request = submit(x["slot"], task(pool[owner-1], g, item=x), note=note)
                if len(request.wire_bytes()) > BODY_BOUND:
                    raise ValueError("Oversized evaluation")
                signatures = triples.setdefault(str(x["scene"]), {})
                signatures[x["arm"]] = fingerprint(request, note)
                requests[request.slot] = request
    if (len(triples) != 8*sum(e["admitted"] for e in enrollment) or len(requests) != 3*len(triples)
            or any(set(t) != set(ARMS) or len(set(t.values())) != 1 for t in triples.values())
            or len({t["off"] for t in triples.values()}) != len(triples)):
        raise ValueError("Unmatched evaluation")
    return requests, dict(enrollment=enrollment, hashes={s: r.sha256 for s, r in requests.items()},
                          history_sha256=digest(canonical(histories)), triples=triples)


def execute(folder, plan, adapter, *, workers=1):
    if type(workers) is not int or workers not in (1, 2):
        raise ValueError("At most two workers")
    allowed, pool = allowed_slots(plan), blocks()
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

    def learn(item):
        g, writer = item
        history, calls = acquire(g, pool[g["owner"]-1], writer, guarded)
        save_same(folder / f"history-{g['owner']}-{writer['arm']}.json", history)
        return history, calls

    learned = run(learn, [(g, w) for g in plan["schedule"] for w in g["writers"]])
    histories = [h for h, _ in learned]
    requests, pin = freeze(plan, pool, histories)
    save_same(folder/"locked.json", pin)

    def evaluate(item):
        g, triple = item
        rows, calls = [], []
        for x in triple:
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
            or len(rows) != len(requests) or len(rows)+36 != len(audit)):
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
    if (first != replay or len(audit) != CAP or count != 157 or len(scores["comparisons"]) != 48
            or scores["registered"]["positive"] != 36
            or any(not x["outcomes"]["off"]["optimal"] for x in scores["comparisons"])
            or any(x["outcomes"]["b"]["delivered"] != (x["width"] > 1) for x in scores["comparisons"])):
        raise ValueError("Unexpected synthetic run")
    return dict(synthetic_only=True, model_calls=0, scripted_slots=CAP, scripted_histories=12,
                scripted_matched_sets=48, scripted_baselines=48, graph_reconstructions=144,
                checkpoints=count, replay_workers=[2, 1], audit_sha256=digest(canonical(audit)),
                score_sha256=digest(canonical(scores)), costly_reuse_pairs=36)
