"""Evaluate isolated readers without letting old evaluations enter the decision context."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock

from research.build_reuse import canonical, digest
from .checklist37_trial import prepare as original_inputs
from .checklist38_design import BODY_BOUND, CAP, READER, STUDY, allowed_slots, original
from .checklist_transfer import bind_reader
from .cross_model import save_same
from .rebuild_state import measure
from .split_forks import _call


def prepare(root, plan, histories):
    allowed_slots(plan)
    before = original()
    tasks, sources, enrollment = original_inputs(root, before, histories)
    schedule, requests = bind_reader(before, sources, plan["draws"])
    if canonical(schedule) != canonical(plan["schedule"]):
        raise ValueError("Wrong transfer assignment")
    return tasks, requests, enrollment


def _run(folder, temp, plan, adapter, workers, histories):
    allowed = allowed_slots(plan)
    paused, mutex, seen = Event(), Lock(), set()

    def guarded(req):
        with mutex:
            if paused.is_set() or req.slot in seen or req.slot not in allowed or req.model != READER:
                raise ValueError("Stopped, reused or unplanned decision")
            seen.add(req.slot)
        expected = req.sha256
        try:
            if len(req.wire_bytes()) > BODY_BOUND:
                raise ValueError("Inputs cannot be truncated")
            reply = adapter(req)
            if expected != req.sha256 or not reply.attempts:
                raise ValueError("Changed request or missing attempt")
            if reply.reported_effort != 'high':
                raise ValueError('Missing high effort receipt')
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
