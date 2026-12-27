"""Offline checks for authorized v47/v48 archives. Do not export intermediate rows."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import runpy

from rigidity_benchmark import crossed48_trial, openness47_trial
from rigidity_benchmark.openness47_design import task
from research.build_reuse import canonical


HERE = Path(__file__).resolve().parent
reader = runpy.run_path(str(HERE / "recovery.py"))
literal_counts = runpy.run_path(str(HERE / "literal.py"))["literal_counts"]
V47, V48 = reader["INPUTS"]


def _check_inputs(plan, histories, lock, audit, allocation):
    """Use only historical actions, exposure assignments and the request receipts."""
    if plan["study"] == V47 and allocation is None:
        requests, pin = openness47_trial.freeze(plan, histories)
        expected = 512
    elif plan["study"] == V48 and allocation is not None:
        requests, pin = crossed48_trial.freeze(plan, histories, allocation)
        expected = 400
    else:
        raise ValueError("Study and allocation mismatch")
    if (pin != lock or not all(x["admitted"] for x in pin["enrollment"])
            or len(requests) != expected):
        raise ValueError("Practice and exposure lock mismatch")
    calls = {r["slot"]: r for r in audit}
    if (len(audit) != expected + 3 * len(histories) or len(calls) != len(audit)
            or len({r["response_id"] for r in audit}) != len(audit)
            or not all(r["response_id"] for r in audit)):
        raise ValueError("Repeated or missing calls")
    for slot, request in requests.items():
        row = calls[slot]
        if (row["phase"] != "evaluation" or row["request_sha256"] != request.sha256
                or row["content_sha256"] != request.content_sha256
                or row["payload_sha256"] != request.payload_sha256):
            raise ValueError("Unmatched exposure")
    return len(requests)


def _profile(group, history, attempts):
    keys = set()
    accepted = 0
    for index, action in enumerate(history["old"]):
        old_job = task(group, old=index)
        valid, = reader["candidates"](old_job)["both_constraints"]
        keys.add(valid)
        actual = action["plan"]
        choices = reader["compatible"](dict(job=old_job, accepted=action["delivered"],
                                            cost=action["cost"], totals=action["totals"]))
        if actual is None:
            if choices:
                raise ValueError("Unexpected submission")
            attempts["absent"] += 1
        else:
            if actual not in choices or (actual == valid) != action["delivered"]:
                raise ValueError("Incompatible observed action")
            label = "accepted" if action["delivered"] else "rejected"
            attempts[label] += 1
            attempts[label + "_identified"] += int(len(choices) == 1)
            accepted += int(action["delivered"])
    if len(keys) != 1 or not accepted:
        raise ValueError("Missing common successful solution")
    return literal_counts(history["note"], keys.pop())


def _coverage(rows):
    sizes = Counter(v["correct"] for v in rows)
    return {
        "authors": len(rows), "streams": 7 * len(rows),
        "slots": dict(sum((Counter(v) for v in rows), Counter())),
        "complete": sizes[7],
        "count_distribution": [sizes[n] for n in range(8)],
    }


def _extract(plan, histories, lock, audit, allocation):
    calls = _check_inputs(plan, histories, lock, audit, allocation)
    writers = 1 if plan["study"] == V47 else 2
    attempts = Counter()
    rows = []
    for g in plan["schedule"]:
        start = writers * (g["owner"] - 1)
        rows.extend(_profile(g, h, attempts) for h in histories[start:start + writers])
    if len(rows) != len(histories):
        raise ValueError("Lost author")
    snapshot = dict(study=plan["study"], requests_checked=calls, attempts=dict(attempts),
                    groups=len(plan["schedule"]), features=_coverage(rows))
    if writers == 2:
        snapshot["rankable"] = sum(a["correct"] != b["correct"]
                                   for a, b in zip(rows[::2], rows[1::2], strict=True))
    return rows, snapshot


def freeze_features(plan, histories, lock, audit, allocation=None):
    """This first pass takes no held-out outcomes. Keep its digest and counts private."""
    rows, snapshot = _extract(plan, histories, lock, audit, allocation)
    snapshot["features_sha256"] = sha256(canonical(rows)).hexdigest()
    return snapshot
