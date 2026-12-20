"""Verify learning records, lock all inputs and execute isolated decisions."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock

from research.build_reuse import canonical, digest
from .cross_model import save_same
from .diversity_learning import _replay, learn
from .compvis32_design import ARMS, BODY_BOUND, SOURCE, STUDY, allowed_slots, lessons, world_of
from .route_breadth import fork
from .selective_graph import Graph, redact
from .split_control import edit_mask
from .receipt_conflict_control import files, physical, products, staged
from .receipt_visibility_control import packet_ids, request, World
from .competing_visibility_control import check_disclosure
from .split_forks import _call
from .split_learning import _inputs, _reserve, _witness
from .split_release import PAIRS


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
    """Bind the same files and authors across goals, then lock every display pair."""
    allowed_slots(plan)
    notes, seen, enrollment = bind(root/"verified", plan["schedule"], histories)
    tasks, packets, requests = {}, {}, {}
    twins, masks = {}, {}
    audit = defaultdict(dict)
    for group in plan["schedule"]:
        if group["owner"] not in enrollment["blocks"]:
            continue
        for item in group["sequence"]:
            world = world_of(group["owner"], item)
            idx, i, slot = item["scene"], item["incumbent"], item["slot"]
            key = idx, i
            if key not in tasks:
                base, layout = files(root/f"scene{idx}-{i}", world, item["heldout"], item["menu_seed"])
                if idx not in packets:
                    _reserve(seen, _inputs(base))
                    packets[idx] = packet_ids(base)
                if packets[idx] != packet_ids(base):
                    raise ValueError("Changed physical inputs within a role reversal")
                tasks[key] = (staged(base, world, i), layout, products(base, world.target))
                plain = World(world.panel, world.width, world.side)
                twins[key] = staged(base, plain, world.stale), plain
            task = tasks[key][0]
            note = None if item["writer"] is None else notes[item["writer"]]
            req = request(task, slot, note, item["visible"])
            if len(req.wire_bytes()) > BODY_BOUND:
                raise ValueError("Over-budget transfer")
            # Coincidentally identical notes are a finding, never an exclusion rule.
            twin, plain = twins[key]
            exposure = key, item["writer"]
            if exposure not in masks:
                masks[exposure] = check_disclosure(task, twin, world, plain, note)
            h = masks[exposure][int(item["visible"])]
            if h[0] != digest(req.wire_bytes()):
                raise ValueError("Assigned bytes differ from the checked competing-failure pair")
            coord = item["side"], item["visible"], item["writer"]
            if coord in audit[idx]:
                raise ValueError("Duplicate exposure")
            audit[idx][coord] = h
            requests[slot] = req
    common = set()
    for idx, block in audit.items():
        keys = {w for _, _, w in block}
        expected = 4*len({None if w is None else notes[w] for w in keys})
        if (len(block) != 12 or len(keys) != len(ARMS) or None not in keys
                or [len(set(col)) for col in zip(*block.values())] != [expected, 4, 2, 1]):
            raise ValueError("Unplanned difference in note, visibility or target")
        for side, visible, writer in block:
            if block[side, visible, writer][1:] != block[side, visible, None][1:]:
                raise ValueError("Extra note information")
            if block[side, visible, writer][2:] != block[side, not visible, writer][2:]:
                raise ValueError("Uncontrolled display change")
        common.add(next(iter(block.values()))[-1])
    n = enrollment["counts"]["eligible"]
    if len(masks) != 24*n or len(tasks) != 8*n or len(requests) != 48*n or len(common) != 4*n or len(packets) != 4*n:
        raise ValueError("Incomplete or duplicate file set")
    return tasks, requests, enrollment


def resolve(bundle, item, terminal, commands):
    task, layout, labels = bundle
    incumbent, target = item["incumbent"], item["target"]
    recipe = PAIRS[incumbent]
    graph = Graph(layout, recipe, edit_mask(recipe, PAIRS[target]))
    visible = redact(commands)
    outcome = graph.evaluate(terminal, visible)
    if commands is not None:
        physical(task, graph, visible, labels, incumbent, target)
        if visible != commands:
            raw = fork(task)
            actual = raw.apply([c.split() for c in commands])
            if (raw.published or [x["status"] for x in actual] != [x["status"] for x in outcome["path"]]
                    or raw.artifact_bytes + raw.operation_work - 12288 != outcome["work"]):
                raise ValueError("Unsafe alias redaction")
    graph.distance.cache_clear()
    return outcome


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
            answer, failure = _call(guarded, req, calls)
            reason = {"model_blocked": "refusal", "model_output_limit": "output_limit",
                      "model_invalid_tool": "invalid", "invalid_response": "invalid", None: "execute"}[failure]
            commands = None if failure else [" ".join(c) for c in answer["actions"]]
            result = resolve(tasks[item["scene"], item["incumbent"]], item, reason, commands)
            record = dict(**item, group=g["name"], commands=commands, outcome=result)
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
    if type(workers) is not int or workers not in range(1, 5):
        raise ValueError("Out-of-range concurrency")
    with TemporaryDirectory() as td:
        return _run(folder, Path(td), plan, adapter, workers)
