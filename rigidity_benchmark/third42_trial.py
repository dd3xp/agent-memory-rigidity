"""Verify learning records, lock all inputs and execute isolated decisions."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock

from research.build_reuse import canonical, digest
from .cross_model import invoke, save_same
from .diversity_learning import _replay, learn
from .diversity_state import LABELS, sites
from .fixed_menu_control import panel
from .split_efficiency import _work
from .split_learning import _inputs, _reserve, _witness
from .split_release import PAIRS, STREAMS, build
from .split_tools import menu
from .third_view import (
    BRIDGE, RECIPES, VIEWS, competitors, compile_release, execute_release, inspect_goal, product_hash,
)
from .third42_design import ATTEMPT_CAP, BODY_BOUND, SOURCE, STUDY, allowed_slots, lessons
from .third42_request import fingerprint, request, visible

GOALS = PAIRS + BRIDGE


def bind(root, schedule, histories):
    rows, notes, seen = [], {}, set()
    for lesson, history in zip(lessons(), histories, strict=True):
        owner = lesson.owner
        rebuilt = _replay(root/str(owner), lesson, history)
        for stamps in rebuilt["inputs"]:
            _reserve(seen, stamps)
        deliveries = _witness(rebuilt["facts"])
        note = rebuilt["note"]
        staged = bool(deliveries and note)
        rows.append(dict(owner=owner, deliveries=len(deliveries), note=note is not None, staged=staged))
        if staged:
            if deliveries[-1][1] != lesson.orders:
                raise ValueError("Final old product did not meet its assigned target")
            notes[owner] = note
    blocks = [g["owner"] for g in schedule if all(h in notes for h in g["sources"])]
    counts = dict(enrolled=len(rows), eligible=len(blocks), eligible_sources=len(notes),
                  decisions=sum(len(h["decisions"]) for h in histories),
                  old_delivered=sum(r["deliveries"] for r in rows), with_note=sum(r["note"] for r in rows),
                  old_attempted=len(rows)*2, attempts=sum(h["usage"][SOURCE]["physical_requests"] for h in histories))
    return notes, seen, dict(rows=rows, counts=counts, blocks=blocks)


def prepare(root, plan, histories):
    """One real catalog per goal and layout. Freeze all inputs before evaluation."""
    allowed_slots(plan)
    notes, seen, enrollment = bind(root/"verified", plan["schedule"], histories)
    tasks, requests = {}, {}
    scenes, twins, arms = defaultdict(set), defaultdict(set), defaultdict(set)
    for group in plan["schedule"]:
        if group["owner"] not in enrollment["blocks"]:
            continue
        name, seed = group["name"], group["heldout"]
        base = build(root/name/"base", seed, group["menu_seed"], "distinct", 4, PAIRS[0])
        stamps = _inputs(base)
        _reserve(seen, stamps)
        hashes = {orders: product_hash(seed, orders) for orders in RECIPES}
        if len(set(hashes.values())) != 9 or hashes[PAIRS[0]] != base.case["target_sha256"]:
            raise ValueError("Ambiguous physical products")
        layouts = {}
        for item in group["sequence"]:
            idx, width, rotation = item["target"], item["width"], item["rotation"]
            key, goal = item["scene"], GOALS[idx]
            if width not in layouts:
                layout = panel(root/name/str(width), base, LABELS[width, rotation])
                expected = sites(group["menu_seed"], width, rotation)
                if (_inputs(layout) != stamps or {r["workspace"]: r["kind"] for r in menu(layout)}
                        != {k: v[0] for k, v in expected.items()}):
                    raise ValueError("Unexpected menu or underlying input difference")
                layouts[width] = layout
            if key not in tasks:
                tasks[key] = inspect_goal(layouts[width], goal, hashes), hashes
            task = tasks[key][0]
            writer = item["writer"]
            if writer is not None:
                old = lessons()[writer-1].orders
                expect = competitors(goal)[item["arm"]] if item["changed"] else goal
                if old != PAIRS[item["source_order"]] or old != expect or writer not in group["sources"]:
                    raise ValueError("Wrong workflow source")
            note = None if writer is None else notes[writer]
            req = request(task, item["slot"], note)
            contract = dict(zip(STREAMS, [VIEWS[k] for k in goal], strict=True))
            scene, twin = fingerprint(req, note, contract)
            if len(req.wire_bytes()) > BODY_BOUND or item["arm"] in arms[key]:
                raise ValueError("Oversized or duplicate slot")
            # Identical notes by different authors are possible. Preserve both decisions.
            scenes[key].add(scene)
            twins[name, width].add(twin)
            arms[key].add(item["arm"])
            requests[item["slot"]] = req
    n = enrollment["counts"]["eligible"]
    if (len(tasks) != 32*n or len(requests) != 80*n or len(scenes) != 32*n or len(twins) != 4*n
            or any(len(v) != 1 for v in (*scenes.values(), *twins.values()))
            or len({next(iter(v)) for v in scenes.values()}) != 32*n
            or any(v != ({"off", "matched"} if k % 32 < 16 else {"off", "uniform", "mixed"})
                   for k, v in arms.items())):
        raise ValueError("Unmatched control, goal or width")
    return tasks, requests, enrollment


def release(adapter, req, calls):
    _, reply, decision = invoke(adapter, req, calls)
    if reply.status != "completed":
        reasons = {"invalid_tool": "invalid", "output_limit": "output_limit", "blocked": "refusal"}
        if reply.status not in reasons:
            raise ValueError("Unresolved provider state")
        return reasons[reply.status], None
    try:
        compile_release(visible(req.content["available_workspaces"]), decision)
    except (KeyError, TypeError, ValueError):
        return "invalid", None
    return "execute", decision


def resolve(bundle, item, terminal, decision):
    task, hashes = bundle
    if decision is None:
        return dict(terminal=terminal, submitted=False, delivered=False, work=0, product=None,
                    commands=[], states=["catalog_inspected"])
    lab = execute_release(task, decision)
    chosen = tuple(decision[k] for k in STREAMS)
    states = [e["status"] for e in lab.trail]
    goal = GOALS[item["target"]]
    final = "published" if chosen == goal else "rejected"
    if (lab.actions_used != 5 or lab.catalog_bytes != 768 or _work(lab) != 12288
            or lab.published != (chosen == goal) or task.case["target_sha256"] != hashes[goal]
            or states != ["catalog_inspected", "read", "read", "materialized", final]
            or any(e["state"]["candidate_sha256"] != hashes[chosen] for e in lab.trail[-2:])):
        raise ValueError("Physical and oracle outputs disagree")
    return dict(terminal=terminal, submitted=True, delivered=lab.published, work=_work(lab),
                product=RECIPES.index(chosen), commands=[e["action"] for e in lab.trail[1:]], states=states)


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
            if len(req.wire_bytes()) > BODY_BOUND:
                raise ValueError("Oversized request")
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
    def acquire(g):
        panel = []
        for owner in g["sources"]:
            history, calls = learn(temp/"learning"/str(owner), lessons()[owner-1], guarded)
            save_same(folder / f"history-{owner}.json", json.loads(canonical(history)))
            panel.append((history, calls))
        return panel

    with ThreadPoolExecutor(max_workers=workers) as pool:
        sources = [entry for panel in pool.map(acquire, plan["schedule"]) for entry in panel]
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
            terminal, decision = release(guarded, req, calls)
            result = resolve(tasks[item["scene"]], item, terminal, decision)
            record = dict(**item, group=g["name"], decision=decision, outcome=result)
            save_same(folder / (req.slot+".json"), record)
            outcomes.append(record)
        return outcomes, calls

    eligible = set(enrollment["blocks"])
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
    if type(workers) is not int or workers not in range(1, 3):
        raise ValueError("Out-of-range concurrency")
    with TemporaryDirectory() as td:
        return _run(folder, Path(td), plan, adapter, workers)


def bounded_sender(send):
    """Bound all physical sends, including byte-identical retries. One fresh worker."""
    from threading import Lock
    import json
    lock = Lock()
    remaining = ATTEMPT_CAP

    def guarded(url, body, key, kind):
        nonlocal remaining
        if (kind != "google" or len(body) > BODY_BOUND
                or json.loads(body)["generationConfig"]["maxOutputTokens"] != 8192
                or json.loads(body)["generationConfig"]["thinkingConfig"]["thinkingLevel"] != "HIGH"):
            raise ValueError("Unregistered provider or budget")
        with lock:
            if not remaining:
                raise RuntimeError("Physical attempt cap reached")
            remaining -= 1
        return send(url, body, key, kind)

    return guarded
