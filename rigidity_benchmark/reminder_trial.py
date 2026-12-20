"""Lock three presentations before observing any held-out decisions."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock

from research.build_reuse import canonical, digest
from .cross_model import save_same
from .reminder_design import SOURCE, STUDY, allowed_slots, assignments
from .incumbent_learning import _replay, last_turn, learn
from .split_learning import BoundHistory, _reserve, _stage, _witness, enrollment
from .reminder_text import render, size
from .selective_trial import _neutral
from .split_control import edit_mask
from .split_efficiency import measure
from .split_forks import _call
from .split_prices import inspect
from .split_tools import FINAL, request


def bind(root, plan, histories):
    roster = assignments()
    if enrollment(roster, cache="cold") != plan["roster_sha256"]:
        raise ValueError("Roster drift")
    seen, eligible, rows, bank = set(), [], [], {}
    for person, history in zip(roster, histories, strict=True):
        owner = person.lesson.owner
        rebuilt = _replay(root/"replay"/str(owner), person.lesson, history)
        for stamps in rebuilt["inputs"]:
            _reserve(seen, stamps)
        deliveries = _witness(rebuilt["facts"])
        wrote = rebuilt["note"] is not None
        rows.append(dict(owner=owner, deliveries=len(deliveries), note=wrote, staged=bool(deliveries and wrote)))
        if deliveries and wrote:
            eligible.append((person, rebuilt, deliveries[-1]))
    for person, history, (episode, pair) in eligible:
        owner = person.lesson.owner
        if pair != person.lesson.orders:
            raise ValueError("Delivery witness disagrees with both old contracts")
        panels = _stage(root/"target"/str(owner), person, history, pair, seen, "cold")
        record = render(history["facts"], size(history["note"]))
        card = canonical(dict(facts=history["facts"], note=history["note"], record=record))
        bank[owner] = BoundHistory(episode+1, panels, card)
    counts = dict(enrolled=len(rows), eligible=len(bank), decisions=sum(len(h["decisions"]) for h in histories),
                  old_delivered=sum(r["deliveries"] for r in rows), with_note=sum(r["note"] for r in rows),
                  old_attempted=len(rows)*2, attempts=sum(h["usage"][SOURCE]["physical_requests"] for h in histories))
    return bank, dict(rows=rows, counts=counts)


def prepare(root, plan, histories):
    """Lock matched triplets after replay of all eight learning histories."""
    allowed_slots(plan)
    bank, enrollment = bind(root/"bound", plan, histories)
    tasks, requests, matched, neutral = {}, {}, {}, {}
    for g in plan["schedule"]:
        h, name = g["owner"], g["name"]
        if h not in bank:
            continue
        siblings, card = bank[h].inputs((g["panel"], g["width"]))
        old = tuple(next(iter(siblings.values())).recipe.split("|"))
        for target, base in siblings.items():
            goal = edit_mask(old, target)
            if goal not in g["goals"]:
                continue
            task = inspect(base, target)
            tasks[name, goal] = task
            for item in g["sequence"]:
                if item["goal"] != goal:
                    continue
                note = None if item["arm"] == "facts" else card[item["arm"]]
                req = last_turn(request(task, item["slot"], SOURCE, FINAL, facts=card["facts"], note=note))
                exposure = "note" if note is not None else "facts"
                pair, same = _neutral(req, dict(card, note=note or card["note"]), dict(item, arm=exposure))
                if (matched.setdefault((name, goal), pair) != pair or neutral.setdefault(name, same) != same
                        or len({(r["kind"], r["bytes_per_artifact"]) for r in req.content["available_workspaces"]}) != g["width"]
                        or {r["bytes_per_artifact"] for r in req.content["available_workspaces"]} != {5888}):
                    raise ValueError("Different inputs beyond note, rule or check")
                requests[item["slot"]] = req
    if (len(requests) != 36*len(bank) or len(matched)*3 != len(requests)
            or len(set(matched.values())) != len(matched)):
        raise ValueError("Wrong or repeated base evaluation state")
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
            task = tasks[g["name"], item["goal"]]
            reason = {"model_blocked": "refusal", "model_output_limit": "output_limit",
                      "model_invalid_tool": "invalid", "invalid_response": "invalid", None: "execute"}[failure]
            commands = None if failure else [" ".join(c) for c in answer["actions"]]
            result = measure(task, g["alternative"], reason, commands)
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
