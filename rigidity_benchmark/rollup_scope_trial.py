"""One v67 allocation and a separate, read-only reconstruction of its results."""

from collections import Counter
from math import isfinite
import time
from urllib.parse import urlsplit

from research.build_reuse import canonical, digest
from .awm64_join import _totals
from .awm64_ledger import check
from .durable_native import InfrastructurePause
from .rollup_cue_trial import Allocation, LANE, _Sender, evaluate
from .rollup_key_ledger import _Audit
from .rollup_scope_design import ATTEMPTS, DECISIONS, MODEL, allocate, assignment, freeze
from .rollup_scope_pairs import evaluate as compare
from .runner import save


def prepare(source):
    check(isfinite(source.released_unix) and source.released_unix > 0, "Missing release")
    expected = {f"formal-{i:04}" for i in range(1153, 2505)}
    expected.update(f"v{v}-formal-{i:04}" for v in (65, 66) for i in range(1, 769))
    calls = source.previous_calls
    ids = frozenset(c["response_id"] for c in calls)
    old = {c["payload_sha256"] for c in calls}
    check(len(calls) == len(ids) == 2888 and {c["slot"] for c in calls} == expected
          and all(isinstance(k, str) and k for k in ids)
          and all(c["model"] == MODEL for c in calls), "Incomplete previous archive index")
    packet, requests = freeze(source.groups, source.histories, source.seed, source.packet["histories"])
    check(canonical(packet) == canonical(source.packet), "Changed locked inputs")
    allowed, jobs = {}, []
    for (slot, owner, cell, arm), req in zip(assignment(allocate(source.seed)), requests, strict=True):
        check(req.slot == slot and req.model == MODEL and req.payload_sha256 not in old,
              "Changed slot, repeated input or wrong model")
        allowed[slot] = dict(model=MODEL, lane=LANE, block=owner, phase="evaluation")
        jobs.append((req, owner, cell, arm))
    check(list(allowed) == [f"formal-{i+1:04}" for i in range(DECISIONS)], "Invalid v67 roster")
    previous = sorted((c["slot"], c["payload_sha256"], c["response_id"]) for c in calls)
    binding = dict(packet=packet, previous=digest(canonical(previous)), released_unix=source.released_unix)
    return Allocation(binding, allowed, jobs, ids)


def _reserved(spent, completed):
    return 0 <= completed <= spent and spent + DECISIONS - completed <= ATTEMPTS


class ScopeSender(_Sender):
    """Apply the smaller v67 reserve before sleeping and before each physical send."""

    def _check_reserve(self):
        if not _reserved(self.spent, self.completed) or self.completed >= DECISIONS:
            raise InfrastructurePause("Reserve one transmission per remaining decision")

    def _wait(self, kind, earliest, first):
        self._check_reserve()
        super()._wait(kind, earliest, first)

    def _send(self, url, body, key, kind):
        self._check_reserve()
        return super()._send(url, body, key, kind)


def run_once(root, source, expected, *, route, key, sender, clock=time.time, sleep=time.sleep):
    address = urlsplit(route)
    check(address.scheme == "https" and address.hostname and address.path in ("", "/")
          and address.username is None and address.password is None and not address.query
          and not address.fragment and key and callable(sender), "Invalid transport")
    check(clock() > source.released_unix and root.is_dir() and not root.is_symlink(), "Release")
    for name in ("requests", "attempts", "results", "suite", "operator-request-repair-v1.json"):
        check(not (root/name).exists() and not (root/name).is_symlink(), "Occupied root")
    batch = prepare(source)
    check(canonical(batch.binding) == canonical(expected), "Input binding")
    (root/"suite").mkdir()
    folder = root/"suite"/LANE
    save(folder/"binding.json", batch.binding)
    adapter = ScopeSender(root, batch, route.rstrip("/"), key, sender, clock, sleep)
    seen = set(batch.previous_ids)
    for job in batch.jobs:
        row, _ = evaluate(adapter, job, seen)
        save(folder/(row["slot"] + ".json"), row)
    check(adapter.completed == DECISIONS <= adapter.spent <= ATTEMPTS, "Terminal count")
    return dict(decisions=adapter.completed, attempts=adapter.spent)


def reconstruct(root, source, expected, *, closed_unix):
    check(isfinite(closed_unix) and closed_unix > source.released_unix, "Invalid closure")
    check(not root.is_symlink() and not (root/"operator-request-repair-v1.json").exists(),
          "Unexpected repair or root")
    batch = prepare(source)
    check(canonical(batch.binding) == canonical(expected), "Unverified input commitment")
    audit = _Audit(root, batch, closed_unix)
    audit.checkpoint(LANE, "binding", expected)
    seen = set(batch.previous_ids)
    panels = {i: {} for i in range(32)}
    attempts, retries = [], []
    for job in batch.jobs:
        row, call = evaluate(audit, job, seen)
        audit.checkpoint(LANE, row["slot"], row)
        panel = panels[row["owner"]-1]
        price, label = row["cell"]
        cell = (price, row["arm"], label)
        check(cell not in panel, "Duplicate decision")
        panel[cell] = row["result"]
        events = call["physical_attempts"]
        attempts.extend(events)
        retries.extend(events[:-1])
        check(_reserved(len(attempts), len(audit.completed)), "Reserve spent")
    audit.finish()
    check(len(audit.completed) == DECISIONS and not audit.unresolved
          and len(attempts) == audit.attempts[LANE] == DECISIONS + len(retries) <= ATTEMPTS,
          "Logical and physical totals differ")
    science = compare(panels)
    check(science["assigned"] == science["observed"] == DECISIONS, "Unresolved panel")
    transport = dict(all_attempts=_totals(attempts), failures=_totals(retries),
                     by_error=dict(Counter(a["status"] for a in retries)))
    return dict(science=science, private_transport=transport)
