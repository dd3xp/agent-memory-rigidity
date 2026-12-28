"""One v66 crossed allocation, using the bounded native receiver and original memory."""

from math import isfinite
import time
from urllib.parse import urlsplit

from research.build_reuse import canonical, digest
from .awm64_ledger import check
from .cross_model import invoke
from .rollup43_trial import terminal
from .rollup_cue_trial import Allocation, LANE, _Sender
from .rollup_key_design import ATTEMPTS, DECISIONS, MODEL, assignment, blocks, freeze
from .rollup_key_score import apply, observe
from .runner import save


def prepare(source):
    """Match a fresh draw against the closed v64 and v65 receipt indices."""
    check(isfinite(source.released_unix) and source.released_unix > 0, "Missing release time")
    check((DECISIONS, ATTEMPTS) == (768, 840), "Different transport budget")
    calls = {c["slot"]: c for c in source.previous_calls}
    expected = {f"formal-{i:04}" for i in range(1153, 2505)}
    expected.update(f"v65-formal-{i:04}" for i in range(1, 769))
    ids = frozenset(c["response_id"] for c in calls.values())
    old = {c["payload_sha256"] for c in calls.values()}
    check(expected == set(calls) and len(source.previous_calls) == len(ids) == 2120
          and all(isinstance(k, str) and k for k in ids)
          and all(c["model"] == MODEL for c in calls.values()), "Incomplete previous archive index")
    packet, reqs = freeze(source.groups, source.histories, source.seed, source.packet["histories"])
    check(canonical(packet) == canonical(source.packet), "Changed locked inputs")
    groups = {g["owner"]: g for g in source.groups}
    jobs, allowed = [], {}
    for (slot, owner, cell, arm), req in zip(assignment(blocks(source.seed)), reqs, strict=True):
        check(req.slot == slot and req.model == MODEL and req.payload_sha256 not in old,
              "Changed slot, repeated input or wrong model")
        allowed[slot] = dict(model=MODEL, lane=LANE, block=owner, phase="evaluation")
        jobs.append((req, owner, cell, arm, groups[owner]))
    check(list(allowed) == [f"formal-{i+1:04}" for i in range(DECISIONS)], "Invalid v66 roster")
    previous = sorted((c["slot"], c["payload_sha256"], c["response_id"]) for c in calls.values())
    binding = dict(packet=packet, previous=digest(canonical(previous)), released_unix=source.released_unix)
    return Allocation(binding, allowed, jobs, ids)


def evaluate(adapter, job, seen):
    req, owner, cell, arm, group = job
    calls = []
    _, reply, args = invoke(adapter, req, calls)
    status, raw = terminal(reply, args)
    current = req.content["job"]
    outcome = apply(current, raw, status)
    observe(group, cell, current, outcome)
    call, = calls
    key = call["response_id"]
    check(isinstance(key, str) and key and key not in seen, "Previous or duplicated response")
    seen.add(key)
    return dict(slot=req.slot, owner=owner, cell=list(cell), arm=arm, result=outcome), call


def run_once(root, source, expected, *, route, key, sender, clock=time.time, sleep=time.sleep):
    """Single-use only. A partial root is evidence, never a restart point."""
    address = urlsplit(route)
    check(address.scheme == "https" and address.hostname and address.path in ("", "/")
          and address.username is None and address.password is None and not address.query and not address.fragment
          and key and callable(sender), "Missing or invalid transport")
    check(clock() > source.released_unix and root.is_dir() and not root.is_symlink(), "Root or release")
    for name in ("requests", "attempts", "results", "suite", "operator-request-repair-v1.json"):
        check(not (root/name).exists() and not (root/name).is_symlink(), "Existing evidence or claim")
    batch = prepare(source)
    check(canonical(batch.binding) == canonical(expected), "Changed source or settlement")
    (root/"suite").mkdir()
    folder = root/"suite"/LANE
    save(folder/"binding.json", batch.binding)
    adapter = _Sender(root, batch, route.rstrip("/"), key, sender, clock, sleep)
    seen = set(batch.previous_ids)
    for job in batch.jobs:
        row, _ = evaluate(adapter, job, seen)
        save(folder/(row["slot"] + ".json"), row)
    check(adapter.completed == DECISIONS <= adapter.spent <= ATTEMPTS, "Unexpected totals")
    return dict(decisions=adapter.completed, attempts=adapter.spent)
