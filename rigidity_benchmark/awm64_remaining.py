"""The exact third v64 main31 window. Require two authenticated, inactive parents.

All three roots and both earlier send manifests are verified by the custodian.
No endpoint, credentials, default dispatch or model access on import.
"""

from dataclasses import dataclass
import json
from math import isfinite
import time

from research.build_reuse import canonical, digest
from . import awm64_unopened as first
from .awm64_design import LIMITS, allowed_slots
from .awm64_interrupted import schedule
from .awm64_join import LANE, MODEL, _physical, _totals
from .awm64_ledger import ReadOnlyLedger, check
from .awm64_roster import collisions
from .awm64_trial import heldout
from .awm64_wait import WAIT_SECONDS
from .awm64_windows import support
from .cross_model import save_same
from .durable_native import InfrastructurePause
from .openness47_score import verify
from .price44_trial import decide


@dataclass
class Prefix:
    binding: dict
    assignments: list
    periods: list
    attempts: list
    identities: set


def _answered(ledger, owner, req):
    calls = []
    result = decide(lambda r: ledger.read(LANE, r), req, calls)
    verify(result, req.content["job"])
    row = dict(slot=req.slot, owner=owner, result=result)
    ledger.checkpoint(LANE, req.slot, row)
    call, = calls
    return row, call


def _account(identities, attempts, call):
    key = call["response_id"]
    check(isinstance(key, str) and key and key not in identities, "Reused provider response")
    identities.add(key)
    attempts.extend(call["physical_attempts"])


def _prefix(plan, parent, second, closed_unix):
    check(isfinite(closed_unix) and closed_unix > parent.closed_unix, "Previous exit time")
    earlier = first.boundary(plan, parent)
    attempts, identities = _physical(parent)
    series = list(schedule(plan[LANE]))
    slots = [item["slot"] for _, item in series]
    check(slots[8:] == parent.partition["unopened"] and slots[7:8] == parent.partition["unknown"]
          and len(set(slots)) == len(slots) == 1024, "Original cut or size changed")
    answers = [json.loads(parent.read(f"suite/main31/{s}.json")) for s in slots[:7]]
    ledger = ReadOnlyLedger(second, plan)
    ledger.checkpoint(LANE, "binding", earlier["binding"])
    ledger.last[MODEL] = parent.closed_unix
    ledger.attempts[LANE] = len(attempts)
    frozen = json.loads(parent.read("suite/main31/freeze.json"))["requests"]
    past = set()
    for name in parent.names:
        if name.startswith("requests/") and name.endswith(".json"):
            record = json.loads(parent.read(name))
            if record["model"] == MODEL:
                past.add(record["payload_sha256"])
    more, future = [], []
    histories = {g["owner"]: json.loads(parent.read(f"suite/main31/history-{g['owner']:02}.json"))
                 for g in plan[LANE]}
    for i, (group, item) in enumerate(series[8:], 8):
        owner = group["owner"]
        req, _ = heldout(group, histories[owner], item, MODEL)
        check(req.slot == slots[i] and req.sha256 == frozen[req.slot]
              and req.payload_sha256 == digest(req.wire_bytes()), "Changed input")
        check(req.payload_sha256 not in past, "Previously issued input")
        if i > 10:
            future.append((owner, req))
            continue
        past.add(req.payload_sha256)
        if i == 10:
            ledger.read(LANE, req, timeout=True)
            gap, = ledger.unresolved[req.slot]
            check(gap["status"] == "TimeoutError" and all(v is None for v in gap["usage"].values()),
                  "Second unknown changed")
            attempts.append(gap)
        else:
            row, call = _answered(ledger, owner, req)
            more.append(row)
            _account(identities, attempts, call)
    ledger.finish()
    check(ledger.last[MODEL] <= closed_unix and ledger.completed == set(slots[8:10])
          and set(ledger.unresolved) == {slots[10]} and ledger.attempts[LANE] == len(attempts) == 139
          and len(identities) == 137 and len({a["receipt_sha256"] for a in attempts}) == 139,
          "Unexpected prior receipts")
    check(collisions(past, [r.payload_sha256 for _, r in future])["disjoint_singletons"]
          == len(future) == 1013, "Future assignment collision")
    periods = [(answers, slots[7]), (more, slots[10])]
    status = support(plan[LANE], periods, slots[11:])
    check(status["period_counts"] == [7, 2] and status["bounds"]["unopened"] == 1013,
          "Invalid previous coverage")
    files = {k: digest((second/k).read_bytes()) for k in ledger.members}
    binding = dict(first=earlier, second=digest(canonical(files)), closed_unix=closed_unix,
                   gaps=[slots[7], slots[10]], prior_attempts=len(attempts), prior_answers=len(identities),
                   physical_left=LIMITS[LANE]-len(attempts), evaluations=len(future),
                   ordered_inputs=digest(canonical([[r.slot, r.sha256, r.payload_sha256] for _, r in future])),
                   wait_seconds=WAIT_SECONDS, lane=LANE, window=3)
    check(binding["physical_left"] == len(future) + 128 == 1141, "Budget differs")
    return Prefix(binding, future, periods, attempts, identities)


def boundary(plan, parent, second, closed_unix):
    return _prefix(plan, parent, second, closed_unix).binding


RETRYABLE = (429, 500, 502, 503, 504)


class _Once(first._RestrictedNative):
    """DurableNative also knows stream retries. Here only complete HTTP errors qualify."""

    def __call__(self, req):
        self.can_send = True
        return super().__call__(req)

    def _wait(self, kind, earliest, first):
        if not self.can_send or not isfinite(earliest):
            raise InfrastructurePause("Uncertain boundary, stop before the next intent")
        super()._wait(kind, earliest, first)

    def _send(self, *args):
        self.can_send = False
        status, headers, raw, error = super()._send(*args)
        self.can_send = status in RETRYABLE and error is None
        return status, headers, raw, error


def run_once(root, plan, parent, second, closed_unix, expected, *, route, key, sender,
             clock=time.time, sleep=time.sleep):
    state = _prefix(plan, parent, second, closed_unix)
    check(canonical(state.binding) == canonical(expected), "Changed continuation")
    check(route.startswith("https://") and key and callable(sender), "Missing transport")
    check(clock() > closed_unix and root.is_dir() and not root.is_symlink(), "Unsafe root or clock")
    for name in ("suite", "attempts", "results", "requests", "operator-request-repair-v1.json"):
        check(not (root/name).exists() and not (root/name).is_symlink(), "Already claimed")
    original = allowed_slots(plan)
    allowed = {req.slot: original[req.slot] for _, req in state.assignments}
    check(all(a["model"] == MODEL and a["phase"] == "evaluation" and a["lane"] == LANE
              for a in allowed.values()), "Out of scope")
    (root/"suite").mkdir()
    folder = root/"suite"/LANE
    save_same(folder/"binding.json", state.binding)
    adapter = _Once(root, allowed, route, key, sender, clock, sleep, state.binding["physical_left"])
    for owner, req in state.assignments:
        check(clock() > closed_unix, "Clock precedes closure")
        calls = []
        result = decide(adapter, req, calls)
        verify(result, req.content["job"])
        call, = calls
        _account(state.identities, state.attempts, call)
        save_same(folder/(req.slot+".json"), dict(owner=owner, slot=req.slot, result=result))
    check(adapter.completed == 1013 and len(state.attempts) == 139 + adapter.spent <= LIMITS[LANE]
          and len(state.identities) == 1150, "Wrong totals")
    return dict(evaluations=adapter.completed, attempts=adapter.spent, parent_unknown=2, complete_batch=False)


def reconcile(plan, parent, second, closed_unix, root, expected):
    """Read all three sources independently. Only the third delta is newly chargeable."""
    state = _prefix(plan, parent, second, closed_unix)
    check(canonical(state.binding) == canonical(expected), "Changed window")
    ledger = ReadOnlyLedger(root, plan)
    ledger.checkpoint(LANE, "binding", state.binding)
    ledger.last[MODEL] = closed_unix
    ledger.attempts[LANE] = len(state.attempts)
    rows = []
    for owner, req in state.assignments:
        row, call = _answered(ledger, owner, req)
        rows.append(row)
        _account(state.identities, state.attempts, call)
        for i in range(1, len(call["physical_attempts"])):
            receipt = json.loads((root/"attempts"/f"{req.slot}.attempt-{i}.json").read_bytes())
            check(receipt["network_error"] is None and receipt["http_status"] in RETRYABLE,
                  "Unapproved recovery")
    ledger.finish()
    check(ledger.attempts[LANE] == len(state.attempts) <= LIMITS[LANE]
          and len({x["receipt_sha256"] for x in state.attempts}) == len(state.attempts)
          and len(state.identities) == 1150, "Unbalanced ledgers")
    combined = support(plan[LANE], state.periods + [(rows, None)], [])
    check(combined["period_counts"] == [7, 2, 1013] and combined["bounds"]["unknown"] == 2,
          "Unexpected coverage")
    return dict(costs=dict(main31=_totals(state.attempts), added=_totals(state.attempts[139:])),
                periods=combined, observed=1022, unknown=2, unopened=0, complete_batch=False)
