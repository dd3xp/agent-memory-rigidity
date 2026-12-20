"""Old learning and single-response decisions on paired availability states. All inputs locked first."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock
import json

from research.build_reuse import canonical, digest
from .cross_model import save_same
from .incumbent_learning import _replay, learn
from .availability_design import SOURCE, STUDY, allowed_slots, assignments
from .availability_state import branch, checked, measure, presentation, signatures
from .selective_control import target_for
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
    tasks, requests, matched, neutral, held = {}, {}, {}, {}, {}
    within_text, within_bit = {}, {}
    for g in plan["schedule"]:
        owner, name = g["owner"], g["name"]
        if owner not in bank:
            continue
        person, old, facts, texts = bank[owner]
        for goal in g["goals"]:
            target = target_for(old, goal)
            base = build(root/name/goal, person.heldout, person.menu_seed, "distinct", g["width"], target)
            task, hashes = checked(base, old, target)
            pair = (_inputs(task), hashes)
            if owner not in held:
                _reserve(seen, pair[0])
                held[owner] = pair
            if held[owner] != pair:
                raise ValueError("Different held-out data or products within an owner")
            for keep in (True, False):
                tasks[name, goal, keep] = branch(task, keep), old, hashes
            for item in g["sequence"]:
                if item["goal"] != goal:
                    continue
                arm, status = item["arm"].split("_")
                keep = status == "keep"
                text = texts[arm]
                req = presentation(task, item["slot"], facts, text, keep)
                by_text, by_bit, full, bare = signatures(req, text, keep)
                if (within_text.setdefault((name, goal, arm), by_text) != by_text
                        or within_bit.setdefault((name, goal, keep), by_bit) != by_bit
                        or matched.setdefault((name, goal), full) != full or neutral.setdefault(name, bare) != bare
                        or len({r["kind"] for r in req.content["available_workspaces"]}) != g["width"]):
                    raise ValueError("Exposure did not isolate availability, note and contract")
                requests[item["slot"]] = req
    if (len(requests) != 36*len(bank) or len(matched)*4 != len(requests)
            or len(within_text) != len(within_bit) or len(within_bit)*2 != len(requests)
            or len(set(matched.values())) != len(matched)):
        raise ValueError("Wrong or repeated base state")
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
            task, old, hashes = tasks[g["name"], item["goal"], item["arm"].endswith("_keep")]
            reason = {"model_blocked": "refusal", "model_output_limit": "output_limit",
                      "model_invalid_tool": "invalid", "invalid_response": "invalid", None: "execute"}[failure]
            commands = None if failure else [" ".join(c) for c in answer["actions"]]
            result = measure(task, old, g["alternative"], reason, commands, hashes)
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
