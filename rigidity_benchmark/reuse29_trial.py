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
from .diversity_state import sites
from .diversity_syntax import order_request
from .reuse29_design import ARMS, BODY_BOUND, SOURCE, STUDY, allowed_slots, lessons, world_of
from .route_breadth import fork
from .selective_graph import redact
from .selective_reuse_control import CHANGED, ReuseGraph, observation, stage, verify_route
from .split_forks import _call
from .split_learning import _inputs, _reserve, _witness
from .split_release import PAIRS


class Masks:
    """Compare serialized Google requests, including authenticated old facts."""
    def __init__(self):
        self.pairs, self.mirrors = {}, {}
        self.arms, self.worlds = defaultdict(set), defaultdict(set)

    def request(self, task, item, w, history):
        arm = item["arm"]
        facts = history["facts"]
        note = history["note"] if arm == "note" else None
        base = observation(task, item["slot"], facts, note)
        req = order_request(item["slot"], base.content)
        wire = req.wire_bytes()
        body = json.loads(wire)
        part = body["contents"][0]["parts"][0]
        data = json.loads(part["text"])
        state = data["state"]
        if (canonical(body) != wire or len(wire) > BODY_BOUND or canonical(data) != canonical(req.content)
                or state["actions_left"] != 16 or state["recipe"] != "|".join(PAIRS[w.source])
                or "candidate_sha256" in state or data["historical_facts"] != json.loads(canonical(facts))
                or len(facts) != 2 or history["owner"] != w.writer+1
                or data["available_workspaces"] != data["current_catalog"]["verified_workspaces"]
                or any(set(r) != {"action", "status"} for r in data["actual_tool_receipts"])
                or data["prepublication_check"] != ("verified" if w.valid else "mismatch")
                or ("saved_experience" in data) != (arm == "note") or arm not in ARMS
                or data.pop("saved_experience", None) != note or bool(note) != (arm == "note")):
            raise ValueError("Wrong exposure, receipt, source, verdict or request bound")
        if arm in self.arms[w]:
            raise ValueError("Duplicate condition")
        self.arms[w].add(arm)

        def mask(index, key):
            part["text"] = canonical(data).decode("utf8")
            stamp = digest(canonical(body))
            if index.setdefault(key, stamp) != stamp:
                raise ValueError("Unplanned native input difference")

        mask(self.pairs, w)
        if w.kind in CHANGED:
            key = w.writer, w.width, w.target
            self.worlds[key].add(w.kind)
            data.pop("prepublication_check")
            mask(self.mirrors, key)
        return req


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
    allowed_slots(plan)
    _, seen, enrollment = bind(root/"verified", plan["schedule"], histories)
    tasks, requests, stamps = {}, {}, {}
    masks = Masks()
    for group in plan["schedule"]:
        owner = group["owner"]
        if owner not in enrollment["blocks"]:
            continue
        for item in group["sequence"]:
            w = world_of(owner, item)
            if w not in tasks:
                here = root/group["name"]/str(w.width)/w.kind
                task = stage(here, w, group["heldout"], group["menu_seed"])
                files = _inputs(task)
                key = owner, w.free
                if key not in stamps:
                    _reserve(seen, files)
                    stamps[key] = files
                if files != stamps[key]:
                    raise ValueError("File reuse changed across methods for one layout")
                tasks[w] = task
            requests[item["slot"]] = masks.request(tasks[w], item, w, histories[owner-1])
    n = enrollment["counts"]["eligible"]
    if (len(tasks) != 12*n or len(requests) != 24*n or len(masks.pairs) != 12*n
            or len(stamps) != 2*n or len(masks.mirrors) != 4*n
            or any(x != set(ARMS) for x in masks.arms.values())
            or any(x != set(CHANGED) for x in masks.worlds.values())):
        raise ValueError("Incomplete comparison")
    return tasks, requests, enrollment


def resolve(task, graph, terminal, commands):
    visible = redact(commands)
    outcome = graph.evaluate(terminal, visible)
    if commands is not None:
        if verify_route(task, graph, visible) != outcome:
            raise ValueError("Graph and physical task disagree")
        if visible != commands:
            # Verify that collapsing unknown aliases preserves the real failed action.
            raw = fork(task)
            actual = raw.apply([c.split() for c in commands])
            if (raw.published or [x["status"] for x in actual] != [x["status"] for x in outcome["path"]]
                    or raw.artifact_bytes + raw.operation_work - 12288 != outcome["work"]):
                raise ValueError("Unsafe alias redaction")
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
            w = world_of(g["owner"], item)
            reason = {"model_blocked": "refusal", "model_output_limit": "output_limit",
                      "model_invalid_tool": "invalid", "invalid_response": "invalid", None: "execute"}[failure]
            commands = None if failure else [" ".join(c) for c in answer["actions"]]
            graph = ReuseGraph(sites(g["menu_seed"], w.width, w.rotation), w)
            result = resolve(tasks[w], graph, reason, commands)
            graph.distance.cache_clear()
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
