"""Validate inherited evidence and the three views before executing any new slot."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock

from research.build_reuse import canonical, digest
from .bank_exposure import MODES, expose
from .bank35_design import BODY_BOUND, CAP, SOURCE, STUDY, VIEWS, allowed_slots
from .common34_trial import Masks, bind
from .cross_model import save_same
from .diversity_state import environment, presentation
from .rebuild_state import measure, products
from .split_control import edit_mask
from .split_forks import _call
from .split_learning import _inputs, _reserve
from .split_release import PAIRS, build


def masks_for_triplet(comparisons, item, req, facts):
    """Restoring just the historical field has to reconstruct identical native inputs."""
    wire = req.wire_bytes()
    body = json.loads(wire)
    part = body["contents"][0]["parts"][0]
    data = json.loads(part["text"])
    mode = item["mode"]
    if (req.slot != item["slot"] or len(wire) > BODY_BOUND or canonical(body) != wire
            or canonical(data["historical_facts"]) != canonical(expose(facts, mode))):
        raise ValueError("Changed history, slot or wire")
    data["historical_facts"] = facts
    part["text"] = canonical(data).decode("utf8")
    restored = canonical(body)
    keys = comparisons.setdefault(item["triplet"], {})
    if (mode in keys or (mode != "empty" and len(restored) != len(wire))
            or (mode == "full" and restored != wire)
            or any(k != digest(restored) for k in keys.values())):
        raise ValueError("Mismatched task or note within triplet")
    keys[mode] = digest(restored)


def prepare(root, plan, histories):
    allowed_slots(plan)
    notes, banks, seen, enrollment = bind(root/"verified", plan["schedule"], histories)
    if enrollment["blocks"] != [1, 2, 3, 4] or len(notes) != 16:
        raise ValueError("Every archived author must remain available")
    tasks, requests = {}, {}
    comparisons = {}
    masks = Masks()
    for group in plan["schedule"]:
        name = group["name"]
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
            req = presentation(tasks[key][0], item["slot"], expose(facts, item["mode"]),
                               notes[owner] if owner else None)
            masks_for_triplet(comparisons, item, req, facts)
            if item["mode"] == "full":
                masks.add(group, item, req, notes, facts)
            requests[item["slot"]] = req
    if (len(tasks) != 16 or len(requests) != CAP or len(masks.scene) != 16 or len(masks.mirror) != 8
            or set(masks.block) != {1, 2, 3, 4} or any(v != set(VIEWS) for v in masks.views.values())
            or len(comparisons) != 64 or any(set(m) != set(MODES) for m in comparisons.values())):
        raise ValueError("Incomplete matched comparisons")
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
