"""Four isolated decisions share all eight historical records in each scene."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock

from research.build_reuse import canonical, digest
from .cross_model import save_same
from .common34_design import BODY_BOUND, SOURCE, STUDY, VIEWS, allowed_slots, sources, lessons
from .diversity_learning import _replay, learn
from .diversity_state import environment, presentation
from .rebuild_state import measure, products
from .split_control import edit_mask
from .split_forks import _call
from .split_learning import _inputs, _reserve, _witness
from .split_release import PAIRS, build


def bind(root, schedule, histories):
    rows, notes, episodes, seen = [], {}, {}, set()
    for lesson, history in zip(lessons(), histories, strict=True):
        owner = lesson.owner
        rebuilt = _replay(root/str(owner), lesson, history)
        for stamps in rebuilt["inputs"]:
            _reserve(seen, stamps)
        deliveries = _witness(rebuilt["facts"])
        episodes[owner] = rebuilt["facts"]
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
    banks = {g["owner"]: [event for h in g["sources"] for event in episodes[h]] for g in schedule}
    return notes, banks, seen, dict(rows=rows, counts=counts, blocks=blocks)


class Masks:
    """Remove only the note, then the current requirement, then the two method vectors."""
    def __init__(self):
        self.scene, self.mirror, self.block = {}, {}, {}
        self.views = defaultdict(set)

    @staticmethod
    def check(table, index, part, body, visible):
        part["text"] = canonical(visible).decode("utf8")
        signature = digest(canonical(body))
        if table.setdefault(index, signature) != signature:
            raise ValueError("Unplanned difference in visible inputs")

    def add(self, group, item, request, notes, facts):
        arm, target, width = (item[k] for k in ("arm", "target", "width"))
        scene = group["owner"], target, width
        owners = dict(zip(group["contracts"], group["sources"], strict=True))
        origin = sources(target)[arm]
        expected = owners.get(origin)
        if (item["reference"] != target ^ 2 or item["source_order"] != origin
                or item["note_owner"] != expected or arm in self.views[scene]
                or request.slot != item["slot"]):
            raise ValueError("Wrong or repeated source")
        self.views[scene].add(arm)
        wire = request.wire_bytes()
        body = json.loads(wire)
        part = body["contents"][0]["parts"][0]
        data = json.loads(part["text"])
        if (canonical(body) != wire or len(wire) > BODY_BOUND or len(facts) != 8
                or canonical(data["historical_facts"]) != canonical(facts)
                or data["state"]["actions_left"] != 19 or data["decisions_left"] != 1
                or ("saved_experience" in data) != (expected is not None)
                or data.pop("saved_experience", None) != (None if expected is None else notes[expected])):
            raise ValueError("Missing history, foreign note or oversize envelope")
        self.check(self.scene, scene, part, body, data)
        data["current_catalog"].pop("current_view_contract")
        self.check(self.mirror, (group["owner"], width), part, body, data)
        offered = data["available_workspaces"]
        menus = data["current_catalog"]["verified_workspaces"]
        if offered != menus or len(offered) != 4:
            raise ValueError("Unmatched menu")
        for e in offered+menus:
            e.pop("kind")
        self.check(self.block, group["owner"], part, body, data)


def prepare(root, plan, histories):
    allowed_slots(plan)
    notes, banks, seen, enrollment = bind(root/"verified", plan["schedule"], histories)
    tasks, requests = {}, {}
    masks = Masks()
    for group in plan["schedule"]:
        name = group["name"]
        if group["owner"] not in enrollment["blocks"]:
            continue
        facts = banks[group["owner"]]
        references, invariant = {}, None
        seed = group["menu_seed"]
        for item in group["sequence"]:
            idx, w = item["target"], item["width"]
            current, old = PAIRS[idx], PAIRS[item["reference"]]
            key = name, idx, w
            if key not in tasks:
                here = root/name/str(idx)
                if idx not in references:
                    references[idx] = build(here/"ref", group["heldout"], seed, "distinct", 4, current)
                task = environment(here/str(w), references[idx], current, seed, w, item["rotation"])
                hashes = products(task, old)
                files = _inputs(task)
                absolute = {edit_mask(old, recipe): i for i, recipe in enumerate(PAIRS)}
                stamp = (files, {k: absolute[v] for k, v in hashes.items()})
                if invariant is None:
                    invariant = stamp
                    _reserve(seen, files)
                if (stamp != invariant or len(hashes) != 4 or hashes[task.case["target_sha256"]] != item["goal"]
                        or item["goal"] != "east"):
                    raise ValueError("Different files, missing product or wrong target")
                tasks[key] = task, old, hashes
            owner = item["note_owner"]
            req = presentation(tasks[key][0], item["slot"], facts, notes[owner] if owner else None)
            masks.add(group, item, req, notes, facts)
            requests[item["slot"]] = req
    n = enrollment["counts"]["eligible"]
    if (len(tasks) != 8*n or len(requests) != 32*n or len(masks.scene) != 8*n or len(masks.mirror) != 4*n
            or set(masks.block) != set(enrollment["blocks"]) or any(v != set(VIEWS) for v in masks.views.values())):
        raise ValueError("Incomplete locked comparisons")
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
            if len(req.wire_bytes()) > BODY_BOUND:
                raise ValueError("Inputs cannot be truncated")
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
            task, old, hashes = tasks[g["name"], item["target"], item["width"]]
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
