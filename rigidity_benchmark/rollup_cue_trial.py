"""One allocation of the v65 cue experiment. No route, credentials or launcher.

The caller authenticates the v64 archive and the input commitment, enforces
exclusive ownership after v64 settlement and supplies the bounded transport.
Only the original 3.5 practice materials cross the boundary into new requests.
"""

from dataclasses import dataclass
from math import isfinite
import time
from urllib.parse import urlsplit

from research.build_reuse import canonical, digest
from .awm64_ledger import check
from .awm64_trial import bounded_sender
from .durable_native import DurableNative, InfrastructurePause
from .openness47_score import verify
from .price44_trial import decide
from .rollup_cue_design import ARMS, ATTEMPTS, DECISIONS, MODEL, allocate, assignment, freeze
from .runner import save


LANE = "main35"
RETRYABLE = (429, 500, 502, 503, 504)


@dataclass(frozen=True)
class Inputs:
    groups: list
    histories: list
    previous_calls: list
    seed: str
    packet: dict
    released_unix: float


@dataclass(frozen=True)
class Allocation:
    binding: dict
    allowed: dict
    jobs: list
    previous_ids: frozenset


def prepare(source):
    """Regenerate the frozen requests and identify each of the 192 exact repeats."""
    check(isfinite(source.released_unix) and source.released_unix > 0, "Missing release time")
    packet, reqs = freeze(source.groups, source.histories, source.seed, source.packet["histories"])
    check(canonical(packet) == canonical(source.packet), "Changed locked inputs")
    calls = {c["slot"]: c for c in source.previous_calls}
    ids = frozenset(c["response_id"] for c in calls.values())
    old = {c["payload_sha256"] for c in calls.values()}
    check(len(calls) == len(source.previous_calls) == len(ids) == 1152 + 200
          and all(isinstance(k, str) and k for k in ids)
          and all(c["model"] == MODEL for c in calls.values()), "Incomplete prior 3.5 index")
    controls = {}
    for g in source.groups:
        for item in g["sequence"]:
            if item["width"] == 2 and item["arm"] in ARMS:
                key = g["owner"], item["changed"], item["arm"]
                check(key not in controls, "Duplicate control")
                controls[key] = calls[item["slot"]]["payload_sha256"]
    check(len(controls) == 192, "Missing control")
    jobs = []
    allowed = {}
    for (slot, owner, cell, arm), req in zip(assignment(allocate(source.seed)), reqs, strict=True):
        changed, rename, reorder = cell
        check(req.slot == slot and req.model == MODEL, "Unexpected assignment")
        if rename or reorder:
            check(req.payload_sha256 not in old, "Transformed input previously used")
        else:
            check(req.payload_sha256 == controls.pop((owner, changed, arm)), "Wrong control input")
        allowed[slot] = dict(model=MODEL, lane=LANE, block=owner, phase="evaluation")
        jobs.append((req, owner, cell, arm))
    check(not controls and len(jobs) == DECISIONS, "Controls or assignments missing")
    previous = sorted((c["slot"], c["payload_sha256"], c["response_id"]) for c in calls.values())
    binding = dict(packet=packet, previous=digest(canonical(previous)), released_unix=source.released_unix)
    check(list(allowed) == [f"formal-{i+1:04}" for i in range(DECISIONS)], "Invalid v65 roster")
    return Allocation(binding, allowed, jobs, ids)


class _Sender(DurableNative):
    """Fail closed on incomplete reads, even with a retryable HTTP status."""

    def __init__(self, root, allocation, route, key, sender, clock, sleep):
        self.expected = iter((req.slot, req.payload_sha256) for req, *_ in allocation.jobs)
        self.release = allocation.binding["released_unix"]
        self.spent = self.completed = 0
        self.current = None
        self.delegate = bounded_sender(sender, LANE)
        super().__init__(root, allocation.allowed, {"google": route}, {"google": key},
                         sender=self._send, clock=clock, sleeper=sleep)

    def _wait(self, kind, earliest, first):
        if not self.permitted or not isfinite(earliest):
            raise InfrastructurePause("Uncertain response or recovery time")
        if self.spent + DECISIONS - self.completed > ATTEMPTS:
            raise InfrastructurePause("Remaining attempts reserved for unissued decisions")
        super()._wait(kind, earliest, first)
        check(self.clock() > self.release, "Clock precedes settlement")

    def _send(self, url, body, key, kind):
        check(self.permitted and self.spent < ATTEMPTS and self.current == (url, digest(body)),
              "Unapproved attempt or changed bytes")
        self.spent += 1
        self.permitted = False
        status, headers, raw, error = self.delegate(url, body, key, kind)
        self.permitted = status in RETRYABLE and error is None
        return status, headers, raw, error

    def __call__(self, req):
        check(self.current is None and req.model == MODEL
              and (req.slot, req.payload_sha256) == next(self.expected, None), "Decision out of order")
        before = self.spent
        self.current = self.routes["google"] + req.path, req.payload_sha256
        self.permitted = True
        reply = super().__call__(req)
        check(self.spent > before and self.spent - before == len(reply.attempts), "Reused receipt")
        self.current = None
        self.completed += 1
        return reply


def evaluate(adapter, job, seen):
    req, owner, cell, arm = job
    calls = []
    result = decide(adapter, req, calls)
    verify(result, req.content["job"])
    call, = calls
    key = call["response_id"]
    check(isinstance(key, str) and key and key not in seen, "Previous or duplicated response")
    seen.add(key)
    return dict(slot=req.slot, owner=owner, cell=list(cell), arm=arm, result=result), call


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
