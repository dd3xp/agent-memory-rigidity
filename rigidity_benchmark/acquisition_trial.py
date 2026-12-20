"""Run exactly four stateless final decisions per frozen acquisition prefix."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock

from .acquisition_design import ARMS, CAP, INPUT_COMMITMENT, SOURCE, STUDY, check_plan, prepare
from .acquisition_score import score
from .cross_model import save_same
from .route_breadth import fork
from .split_forks import _call

FAILURES = {"model_blocked": "refusal", "model_output_limit": "output_limit",
            "model_invalid_tool": "invalid", "invalid_response": "invalid"}


def allowed_slots(layout):
    check_plan(layout)
    return {row["slot"]: dict(model=SOURCE, phase="acquisition", block=row["owner"],
                               episode=row["episode"], arm=row["arm"])
            for row in layout["schedule"]}


def apply_batch(original, actions, failure):
    """Record physical progress and end at the first rejection, even with a valid tail."""
    if (failure is None) != bool(actions):
        raise ValueError("A decision needs exactly one action batch or one terminal failure")
    task = fork(original)
    events = [] if failure else task.apply(actions)
    steps = [dict(status=e["status"], reason=e.get("reason")) for e in events]
    delivered = task.published
    if (task.actions_used != original.actions_used + len(steps)
            or delivered != bool(steps and steps[-1]["status"] == "published")
            or task.catalog_bytes != original.catalog_bytes):
        raise ValueError("Changed the frozen lookup, action count or physical outcome")
    if failure:
        terminal = FAILURES[failure]
    elif delivered:
        terminal = "published"
    elif steps[-1]["status"] == "rejected":
        if steps[-1]["reason"] == "incorrect_release":
            terminal = "wrong_product" if task.candidate is not None else "missing_product"
        else:
            terminal = "rejected"
    else:
        terminal = {"read": "ended_read", "materialized": "ended_compute", "reset": "ended_reset"}[
            steps[-1]["status"]]
    return dict(terminal=terminal, delivered=delivered, path=steps, lookup_work=task.catalog_bytes,
                read_work=task.artifact_bytes, process_work=task.operation_work,
                incremental_work=task.artifact_bytes + task.operation_work)


def summarize(plan, report):
    if report["study"] != STUDY or len(report["rows"]) != CAP:
        raise ValueError("Wrong study or incomplete outcome list")
    successes = {}
    for item, row in zip(plan["schedule"], report["rows"], strict=True):
        if any(row[k] != v for k, v in item.items()):
            raise ValueError("Out-of-order or mismatched treatment")
        result = row["outcome"]
        steps = result["path"]
        if (result["delivered"] != bool(steps and steps[-1]["status"] == "published")
                or result["delivered"] != (result["terminal"] == "published")):
            raise ValueError("Unsupported delivery claim")
        successes[row["slot"]] = result["delivered"]
    return score(plan, successes)


def _run(folder, root, plan, adapter, workers):
    allowed = allowed_slots(plan)
    states, requests = prepare(root, plan)
    pins = {s: r.sha256 for s, r in requests.items()}
    save_same(folder/"locked.json", dict(study=STUDY, plan=check_plan(plan),
                                        inputs=pins, commitment=INPUT_COMMITMENT))
    stopped, mutex, seen = Event(), Lock(), set()

    def guarded(req):
        with mutex:
            if (stopped.is_set() or req.slot in seen or req.model != SOURCE
                    or req.sha256 != pins[req.slot]):
                raise ValueError("Paused, altered or repeated model input")
            seen.add(req.slot)
        result = adapter(req)
        if req.sha256 != pins[req.slot] or not result.response_id or not result.attempts:
            raise ValueError("Changed decision or missing native receipt")
        return result

    def run_state(group):
        try:
            owner, episode = group[0]["owner"], group[0]["episode"]
            task, _ = states[owner, episode]
            records, calls = [], []
            for item in group:
                if (item["owner"], item["episode"]) != (owner, episode):
                    raise ValueError("Interleaved states")
                req = requests[item["slot"]]
                answer, failure = _call(guarded, req, calls)
                calls[-1].update(allowed[req.slot])
                actions = answer["actions"] if answer else None
                outcome = apply_batch(task, actions, failure)
                row = dict(item, commands=actions, failure=failure, outcome=outcome)
                save_same(folder/(req.slot+".json"), row)
                records.append(row)
            return records, calls
        except BaseException:
            stopped.set()
            raise

    groups = [plan["schedule"][i:i+len(ARMS)] for i in range(0, CAP, len(ARMS))]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        done = list(pool.map(run_state, groups))
    rows = [row for records, _ in done for row in records]
    audit = [event for _, calls in done for event in calls]
    if (set(pins) != seen or [c["slot"] for c in audit] != list(allowed)
            or len({c["response_id"] for c in audit}) != CAP):
        raise ValueError("Incomplete or repeated decision evidence")
    report = dict(study=STUDY, rows=rows)
    summarize(plan, report)
    return report, audit


def execute(folder, plan, adapter, *, workers=1):
    if type(workers) is not int or workers not in range(1, 5):
        raise ValueError("Out-of-range concurrency")
    with TemporaryDirectory() as tmp:
        return _run(folder, Path(tmp), plan, adapter, workers)
