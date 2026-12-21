"""Freeze an eight-position same-author comparison before any provider call."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock

from research.build_reuse import canonical, digest
from .checklist37_design import ARMS, BODY_BOUND, CAP, SOURCE, STUDY, allowed_slots
from .common34_trial import bind
from .cross_model import save_same
from .diversity_state import environment, presentation
from .pair36_trial import examples
from .plan_scaffold import compose, normalized, outline
from .rebuild_state import measure, products
from .split_control import edit_mask
from .split_forks import _call
from .split_learning import _inputs, _reserve
from .split_release import PAIRS, build


def prepare(root, plan, histories):
    allowed_slots(plan)
    notes, banks, seen, enrollment = bind(root/"verified", plan["schedule"], histories)
    if enrollment["blocks"] != [1, 2, 3, 4] or set(notes) != set(range(1, 17)):
        raise ValueError("Every archived author must remain available")
    tasks, requests, wires = {}, {}, set()
    scenes, twins, arms = defaultdict(set), defaultdict(set), defaultdict(set)
    for group in plan["schedule"]:
        name, seed = group["name"], group["menu_seed"]
        records = examples(group, plan["schedule"], banks)
        refs, invariant = {}, None
        for item in group["sequence"]:
            idx, width, ref = (item[k] for k in ("target", "width", "reference"))
            current, old = PAIRS[idx], PAIRS[ref]
            key = name, idx, width
            if key not in tasks:
                here = root/name/str(idx)
                if idx not in refs:
                    refs[idx] = build(here/"ref", group["heldout"], seed, "distinct", 4, current)
                task = environment(here/str(width), refs[idx], current, seed, width, item["rotation"])
                hashes = products(task, old)
                files = _inputs(task)
                absolute = {edit_mask(old, pair): i for i, pair in enumerate(PAIRS)}
                stamp = (files, {k: absolute[v] for k, v in hashes.items()})
                if invariant is None:
                    invariant = stamp
                    _reserve(seen, files)
                if (stamp != invariant or len(hashes) != 4 or hashes[task.case["target_sha256"]] != item["goal"]
                        or edit_mask(old, current) != item["goal"]):
                    raise ValueError("Different files, missing product or wrong goal")
                tasks[key] = task, old, hashes
            task = tasks[key][0]
            writer = group["sources"][group["contracts"].index(ref)]
            owner = writer if item["arm"].startswith("O") else None
            facts = [records[k] for k in item["examples"]]
            if (item["writer"] != writer or item["note_owner"] != owner or set(item["examples"]) != {ref ^ 1, ref ^ 2}
                    or compose(facts, task.catalog["current_view_contract"]) != current):
                raise ValueError("Unmatched author or incomplete evidence")
            note = notes.get(owner)
            req = outline(presentation(task, item["slot"], facts, note), item["outlined"])
            wire = req.wire_bytes()
            scene, twin = normalized(wire, facts, note, item["outlined"])
            if len(wire) > BODY_BOUND or digest(wire) in wires:
                raise ValueError("Oversized or repeated input")
            wires.add(digest(wire))
            scenes[key].add(scene)
            twins[writer].add(twin)
            arms[key].add(item["arm"])
            requests[item["slot"]] = req
    if (len(tasks) != 32 or len(requests) != CAP or len(scenes) != 32 or len(twins) != 16
            or any(len(v) != 1 for v in (*scenes.values(), *twins.values()))
            or any(v != set(ARMS) for v in arms.values())):
        raise ValueError("Unmatched native requests or missing cells")
    return tasks, requests, enrollment


def _run(folder, temp, plan, adapter, workers, histories):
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

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(run_group, plan["schedule"]))
    audit = [c for _, calls in results for c in calls]
    rows = [r for outcomes, _ in results for r in outcomes]
    ids = [c["response_id"] for c in audit if c["response_id"]]
    if (len(seen) != len(audit) or seen != {c["slot"] for c in audit} or len(ids) != len(audit) or len(ids) != len(set(ids))
            or len(rows) != len(locked) or len(rows) != CAP or len(audit) != CAP):
        raise ValueError("Lost, duplicated or foreign decisions")
    for c in audit:
        c.update(allowed[c["slot"]])
    return json.loads(canonical(dict(study=STUDY, history_sha256=digest(canonical(histories)),
                                     prior_enrollment=enrollment, rows=rows))), audit


def execute(folder, plan, adapter, *, histories, workers=1):
    if type(workers) is not int or workers not in range(1, 5):
        raise ValueError("Out-of-range concurrency")
    with TemporaryDirectory() as td:
        return _run(folder, Path(td), plan, adapter, workers, histories)
