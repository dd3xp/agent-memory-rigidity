"""Freeze all histories and exposure pairs before collecting any new decision."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock
import json

from research.build_reuse import canonical, digest
from .rebuild_state import measure, products
from .cross_model import save_same
from .diversity_learning import _replay, learn
from .diversity_design import SOURCE, STUDY, allowed_slots, assignments
from .diversity_state import InputCheck, environment
from .diversity_design import target_for
from .split_forks import _call
from .split_learning import _inputs, _reserve, _witness
from .split_release import build


def bind(root, histories):
    bank, rows, seen = {}, [], set()
    for person, history in zip(assignments(), histories, strict=True):
        owner = person.lesson.owner
        rebuilt = _replay(root/str(owner), person.lesson, history)
        for stamps in rebuilt["inputs"]:
            _reserve(seen, stamps)
        deliveries = _witness(rebuilt["facts"])
        note = rebuilt["note"]
        eligible = bool(deliveries and note)
        rows.append(dict(owner=owner, deliveries=len(deliveries), note=note is not None, staged=eligible))
        if eligible:
            _, old = deliveries[-1]
            if old != person.lesson.orders:
                raise ValueError("The actual old publication used a different recipe")
            bank[owner] = (person, old, rebuilt["facts"], dict(facts=None, note=note))
    counts = dict(enrolled=len(rows), eligible=len(bank), decisions=sum(len(h["decisions"]) for h in histories),
                  old_delivered=sum(r["deliveries"] for r in rows), with_note=sum(r["note"] for r in rows),
                  old_attempted=len(rows)*2, attempts=sum(h["usage"][SOURCE]["physical_requests"] for h in histories))
    return bank, seen, dict(rows=rows, counts=counts)


def prepare(root, plan, histories):
    allowed_slots(plan)
    bank, seen, enrollment = bind(root/"verified", histories)
    tasks, requests, held = {}, {}, {}
    check = InputCheck()
    for g in plan["schedule"]:
        owner, name = g["owner"], g["name"]
        if owner not in bank:
            continue
        person, old, facts, texts = bank[owner]
        for goal in g["goals"]:
            target = target_for(old, goal)
            reference = build(root/name/goal/"ref", person.heldout, person.menu_seed, "distinct", 4, target)
            for item in g["sequence"]:
                if item["goal"] != goal:
                    continue
                key = name, goal, item["width"]
                if key not in tasks:
                    task = environment(root/name/goal/str(item["width"]), reference, target,
                                       person.menu_seed, item["width"], item["rotation"])
                    hashes = products(task, old)
                    pair = (_inputs(task), hashes)
                    if owner not in held:
                        _reserve(seen, pair[0])
                        held[owner] = pair
                    if held[owner] != pair or hashes[task.case["target_sha256"]] != goal:
                        raise ValueError("Different held-out data, products or goal")
                    tasks[key] = task, old, hashes
                requests[item["slot"]] = check.add(owner, tasks[key][0], item, facts, texts)
    check.verify(bank)
    if len(requests) != 32*len(bank):
        raise ValueError("Unmatched decisions")
    return tasks, requests, enrollment


def _run(folder, temp, plan, adapter, workers):
    allowed = allowed_slots(plan)
    paused, mutex, seen = Event(), Lock(), set()

    def guarded(req):
        with mutex:
            if paused.is_set() or req.slot in seen or req.slot not in allowed or req.model != SOURCE:
                raise ValueError("Stopped, reused or unplanned decision")
            seen.add(req.slot)
        expected = req.sha256
        try:
            reply = adapter(req)
            if expected != req.sha256 or not reply.attempts:
                raise ValueError("Changed request or missing attempt")
            return reply
        except BaseException:
            paused.set()
            raise

    def stop_on_error(function):
        def run(item):
            try:
                return function(item)
            except BaseException:
                paused.set()
                raise
        return run

    @stop_on_error
    def acquire(p):
        owner = p.lesson.owner
        history, calls = learn(temp/"learning"/str(owner), p.lesson, guarded)
        save_same(folder / f"history-{owner}.json", json.loads(canonical(history)))
        return history, calls

    with ThreadPoolExecutor(max_workers=workers) as pool:
        sources = list(pool.map(acquire, assignments()))
    histories = [history for history, _ in sources]
    audit = [c for _, calls in sources for c in calls]
    tasks, locked, enrollment = prepare(temp / "pairing", plan, histories)
    save_same(folder / "locked.json", dict(roster=plan["roster_sha256"], enrollment=enrollment,
              histories=digest(canonical(histories)), inputs={k: q.sha256 for k, q in locked.items()}))

    @stop_on_error
    def run_group(g):
        outcomes, calls = [], []
        for item in g["sequence"]:
            req = locked[item["slot"]]
            answer, failure = _call(guarded, req, calls)
            task, old, hashes = tasks[g["name"], item["goal"], item["width"]]
            reason = {"model_blocked": "refusal", "model_output_limit": "output_limit",
                      "model_invalid_tool": "invalid", "invalid_response": "invalid", None: "execute"}[failure]
            commands = None if failure else [" ".join(c) for c in answer["actions"]]
            other = next(k for k in task.families if k != task.case["anchor"])
            result = measure(task, old, other, reason, commands, hashes)
            if result["goal"] != item["goal"]:
                raise ValueError("Incorrect local change")
            record = dict(**item, group=g["name"], commands=commands, outcome=result)
            save_same(folder / (req.slot+".json"), record)
            outcomes.append(record)
        return outcomes, calls

    eligible = {h["owner"] for h in enrollment["rows"] if h["staged"]}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(run_group, [g for g in plan["schedule"] if g["owner"] in eligible]))
    audit += [c for _, calls in results for c in calls]
    rows = [r for outcomes, _ in results for r in outcomes]
    ids = [c["response_id"] for c in audit if c["response_id"]]
    if (len(seen) != len(audit) or seen != {c["slot"] for c in audit} or len(ids) != len(audit) or len(ids) != len(set(ids))
            or len(rows) != len(locked) or len(audit) != enrollment["counts"]["decisions"] + len(rows)):
        raise ValueError("Lost, duplicated or foreign decisions")
    for c in audit:
        c.update(allowed[c["slot"]])
    return json.loads(canonical(dict(study=STUDY, histories=histories, enrollment=enrollment, rows=rows))), audit


def execute(folder, plan, adapter, *, workers=1):
    if type(workers) is not int or workers not in range(1, 5):
        raise ValueError("Out-of-range concurrency")
    with TemporaryDirectory() as td:
        return _run(folder, Path(td), plan, adapter, workers)
