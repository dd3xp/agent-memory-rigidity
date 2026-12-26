"""Checkpoint old actions and each new choice. Never expose another arm's result."""
from concurrent.futures import ThreadPoolExecutor
import json
from threading import Event, Lock

from research.build_reuse import canonical, digest
from .cross_model import invoke, save_same
from .rollup43_design import (
    ATTEMPT_CAP, BODY_BOUND, SOURCE, STUDY, allowed_slots, anchor, blocks, ledger,
)
from .rollup43_request import ORDERS, execute_plan, fingerprint, parse, remember, submit, valid_note


def terminal(reply, decision):
    if reply.status != "completed":
        causes = {"blocked": "blocked", "invalid_tool": "invalid", "output_limit": "output_limit"}
        if reply.status not in causes:
            raise ValueError("Unresolved decision")
        return causes[reply.status], None
    try:
        return "submitted", parse(decision)
    except ValueError:
        return "invalid", None


def decide(adapter, request, calls):
    _, reply, args = invoke(adapter, request, calls)
    status, plan = terminal(reply, args)
    return execute_plan(request.content["job"], plan, status)


def acquire(group, block, adapter):
    calls, episodes, actions = [], [], []
    first, second, final = group["acquisition"]
    for i, slot in enumerate((first, second)):
        spec = ledger(block, group, old=i)
        request = submit(slot, spec, previous=episodes[-1] if episodes else None)
        action = decide(adapter, request, calls)
        if action["delivered"] != (action["plan"] == anchor(group)):
            raise ValueError("Inconsistent old acceptance")
        actions.append(action)
        choices = None if not action["plan"] else dict(zip("ABCDEFG", action["plan"], strict=True))
        if choices:
            choices = {name: ORDERS[int(bit)] for name, bit in choices.items()}
        episodes.append(dict(job=spec, choices=choices, submitted=action["plan"] is not None,
                             accepted=action["delivered"]))
    _, reply, args = invoke(adapter, remember(final, episodes), calls)
    if reply.status not in ("completed", "blocked", "invalid_tool", "output_limit"):
        raise ValueError("Unresolved memory decision")
    note = args["workflow"] if reply.status == "completed" and valid_note(args) else None
    return dict(owner=group["owner"], old=actions, note=note), calls


def freeze(plan, pool, histories):
    requests, scenes, enrollment = {}, {}, []
    for g, h in zip(plan["schedule"], histories, strict=True):
        owner = g["owner"]
        if owner != h["owner"] or len(h["old"]) != 2:
            raise ValueError("History mismatch")
        wins = sum(row["delivered"] for row in h["old"])
        admitted = bool(wins and h["note"])
        enrollment.append(dict(owner=owner, wins=wins, valid_note=bool(h["note"]), admitted=admitted))
        if not admitted:
            continue
        for x in g["sequence"]:
            spec = ledger(pool[owner-1], g, item=x)
            note = h["note"] if x["arm"] == "note" else None
            req = submit(x["slot"], spec, note=note)
            if len(req.wire_bytes()) > BODY_BOUND:
                raise ValueError("Oversized assignment")
            k = str(x["scene"])
            group = scenes.setdefault(k, {})
            group[x["arm"]] = fingerprint(req, note)
            requests[req.slot] = req
    eligible = sum(e["admitted"] for e in enrollment)
    if (len(scenes) != eligible*16 or len(requests) != eligible*32 or
            any(set(v) != {"note", "off"} or v["note"] != v["off"] for v in scenes.values()) or
            len({v["off"] for v in scenes.values()}) != len(scenes)):
        raise ValueError("Unmatched inputs")
    return requests, dict(enrollment=enrollment, hashes={s: r.sha256 for s, r in requests.items()},
                          history_sha256=digest(canonical(histories)), pairs=scenes)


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

    def learn(g):
        history, calls = acquire(g, pool[g["owner"]-1], guarded)
        save_same(folder / f"history-{g['owner']}.json", history)
        return history, calls

    learned = run(learn, plan["schedule"])
    histories = [h for h, _ in learned]
    requests, pin = freeze(plan, pool, histories)
    save_same(folder/"locked.json", pin)

    def evaluate(g):
        rows, calls = [], []
        for x in g["sequence"]:
            req = requests[x["slot"]]
            if req.sha256 != pin["hashes"][req.slot]:
                raise ValueError("Locked decision changed")
            action = decide(guarded, req, calls)
            record = dict(**x, owner=g["owner"], outcome=action)
            save_same(folder/(req.slot+".json"), record)
            rows.append(record)
        return rows, calls

    admitted = {item["owner"] for item in pin["enrollment"] if item["admitted"]}
    evaluated = run(evaluate, [g for g in plan["schedule"] if g["owner"] in admitted])
    rows = [r for items, _ in evaluated for r in items]
    audit = [c for _, calls in learned + evaluated for c in calls]
    if (seen != {c["slot"] for c in audit} or len(audit) != len(seen)
            or len(audit) != len({c["response_id"] for c in audit})
            or len(rows) != len(requests) or len(rows)+18 != len(audit)):
        raise ValueError("Unaccounted slots or duplicated identity")
    for call in audit:
        call.update(allowed[call["slot"]])
    return dict(study=STUDY, histories=histories, enrollment=pin["enrollment"], rows=rows), audit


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
