"""A different reader, the exact same evidence and a single independent allocation."""
import json
from threading import Lock

from research.build_reuse import canonical, digest
from .checklist37_design import ARMS, ATTEMPT_CAP, BODY_BOUND, CAP, SOURCE as WRITER, plan as original
from .checklist_transfer import roster
from .native_requests import TRANSFER_MODEL as READER

STUDY = "release-v38-checklist-transfer"
PARENT = "b7f227a131ddb3bca1361338c07e01ddf0e7b62a"
DRAWS = dict(order_seed=12502361652424017628, f_bits=1708798653, o_bits=1122254059)


def plan():
    before = original()
    schedule = roster(before, **DRAWS)
    return dict(study=STUDY, parent=PARENT, history_source=before["history_source"],
                checklist=before["checklist"], previous_design=digest(canonical(before)),
                draws=dict(DRAWS), model=READER, writer=WRITER, cap=CAP, attempt_cap=ATTEMPT_CAP,
                actions_left=19, decisions_left=1, workspaces=4, prefix="paid_catalog_only",
                max_body_bytes=BODY_BOUND, schedule=schedule, roster_sha256=digest(canonical(schedule)))


def check_plan(value):
    if canonical(value) != canonical(plan()):
        raise ValueError("Unregistered evaluator, source pairing, sequence or budget")
    return digest(canonical(value))


def allowed_slots(value):
    check_plan(value)
    allowed = {}
    for group in value["schedule"]:
        for row in group["sequence"]:
            allowed[row["slot"]] = dict(model=READER, phase="evaluation", block=group["owner"],
                                         folder=group["name"], **{k: v for k, v in row.items() if k != "slot"})
    if (set(allowed) != {f"formal-{n:04}" for n in range(5001, 5129)}
            or {v["source_slot"] for v in allowed.values()} != {f"formal-{n:04}" for n in range(4001, 4129)}):
        raise ValueError("Missing or duplicate source or target slot")
    return allowed


def bounded_sender(send, bindings):
    """A new worker may send only the preflighted bodies and at most 144 physical requests."""
    required = {r.payload_sha256 for r in bindings.values()}
    if len(bindings) != CAP or len(required) != CAP or set(bindings) != set(allowed_slots(plan())):
        raise ValueError("Missing or duplicate registered input")
    lock, left = Lock(), ATTEMPT_CAP

    def guarded(url, body, key, kind):
        nonlocal left
        if (kind != "responses" or not url.startswith("https://") or not url.endswith("/v1/responses")
                or len(body) > BODY_BOUND or digest(body) not in required):
            raise ValueError("Unregistered transfer body or route")
        envelope = json.loads(body)
        if (envelope["model"] != READER or envelope["reasoning"] != dict(effort="high")
                or envelope["store"] is not False):
            raise ValueError("Transfer settings changed")
        with lock:
            if not left:
                raise RuntimeError("Physical attempt cap reached")
            left -= 1
        return send(url, body, key, kind)

    return guarded


def verify_checkpoints(locked, rows, decisions, checkpoints):
    """The only outputs are one frozen assignment and its ordered transfer decisions."""
    roster = plan()
    names = list(allowed_slots(roster))
    hashes = locked["inputs"]
    if (locked["roster"] != roster["roster_sha256"] or set(hashes) != set(names)
            or [r["slot"] for r in rows] != names
            or any(len(s) != 64 or set(s)-set("0123456789abcdef") for s in hashes.values())):
        raise ValueError("Incomplete assignment")
    if set(checkpoints) != {"locked.json", *(s+".json" for s in names)} or checkpoints["locked.json"] != locked:
        raise ValueError("Unexpected or missing checkpoint")
    if len(decisions) != CAP or {c["slot"]: c["request_sha256"] for c in decisions} != hashes:
        raise ValueError("Unbound decisions")
    if any(checkpoints[r["slot"]+".json"] != r for r in rows):
        raise ValueError("Checkpoint differs from report")
    return len(rows)
