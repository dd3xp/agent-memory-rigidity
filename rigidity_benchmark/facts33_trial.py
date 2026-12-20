"""Restore fixed histories. Construct and lock both policy views before any call."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock
import json

from research.build_reuse import canonical, digest
from .compvis32_trial import prepare as restore, resolve
from .cross_model import save_same
from .diversity_syntax import OrderRequest
from .facts33_design import CAP, SOURCE, STUDY, allowed_slots, source_plan
from .paired_episode_facts import paired_facts
from .split_forks import _call


def prepare(root, plan, source):
    """Check the archived goals, authors, enrollment and every historical transfer view."""
    allowed_slots(plan)
    old = source_plan()
    report = source["report"]
    histories = report["histories"]
    if report["study"] != old["study"] or digest(canonical(old)) != plan["source_plan_sha256"]:
        raise ValueError("Foreign source")
    tasks, previous, enrollment = restore(root, old, histories)
    records = {c["slot"]: c for c in source["audit"] if c["phase"] == "evaluation"}
    if (len(records) != 192 or len(source["audit"]) != 216 or set(previous) != set(records)
            or enrollment != report["enrollment"] or enrollment["blocks"] != [1, 2, 3, 4]):
        raise ValueError("Incomplete source cohort")
    for slot, req in previous.items():
        c = records[slot]
        if (c["model"], c["payload_sha256"], c["request_sha256"]) != (SOURCE, req.payload_sha256, req.sha256):
            raise ValueError("Historical view no longer matches its wire digest")
    views = {(r["scene"], r["side"], r["arm"]): previous[r["slot"]]
             for g in old["schedule"] for r in g["sequence"] if not r["visible"]}
    requests = {}
    for group in plan["schedule"]:
        sequence = group["sequence"]
        for first, second in zip(sequence[::2], sequence[1::2], strict=True):
            scene, side, role = first["scene"], first["side"], first["arm"]
            author = histories[first["writer"]-1]
            target = first["target"] if role == "current" else first["incumbent"] ^ 3
            pair = paired_facts(views[scene, side, "off"], views[scene, side, role], author, target)
            for row in (first, second):
                req = pair[int(row["augmented"])]
                scheduled = OrderRequest(row["slot"], SOURCE, req.content)
                if scheduled.wire_bytes() != req.wire_bytes() or scheduled.slot in previous:
                    raise ValueError("Slot leaked or reused")
                requests[row["slot"]] = scheduled
    if len(requests) != CAP:
        raise ValueError("Incomplete locked schedule")
    return tasks, requests, enrollment


def _run(folder, temp, plan, source, adapter, workers):
    allowed = allowed_slots(plan)
    tasks, locked, enrollment = prepare(temp, plan, source)
    save_same(folder/"locked.json", dict(roster=plan["roster_sha256"], enrollment=enrollment,
              histories=digest(canonical(source["report"]["histories"])),
              inputs={k: q.sha256 for k, q in locked.items()}))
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

    def run_group(group):
        try:
            return evaluate(group)
        except BaseException:
            paused.set()
            raise

    def evaluate(g):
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

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(run_group, plan["schedule"]))
    audit = [c for _, calls in results for c in calls]
    rows = [r for outcomes, _ in results for r in outcomes]
    ids = [c["response_id"] for c in audit if c["response_id"]]
    if (len(audit) != CAP or len(rows) != CAP or len(set(ids)) != CAP or seen != set(allowed)
            or [c["slot"] for c in audit] != list(locked)):
        raise ValueError("Lost, duplicated or foreign decision")
    for c in audit:
        c.update(allowed[c["slot"]])
    report = dict(study=STUDY, enrollment=enrollment, rows=rows,
                  source_histories_sha256=digest(canonical(source["report"]["histories"])))
    return json.loads(canonical(report)), audit


def execute(folder, plan, source, adapter, *, workers=1):
    if type(workers) is not int or workers not in range(1, 5):
        raise ValueError("Out-of-range concurrency")
    with TemporaryDirectory() as td:
        return _run(folder, Path(td), plan, source, adapter, workers)
