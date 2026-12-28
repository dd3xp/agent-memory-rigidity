"""Reconstruct v65 terminal actions from an authenticated, closed native ledger.

No live adapter or sender is used. Interrupted evidence must remain separate
and cannot enter the complete-panel analysis through this entry point.
"""

from collections import Counter
from math import isfinite

from research.build_reuse import canonical
from .awm64_join import _totals
from .awm64_ledger import ReadOnlyLedger, _timestamp, check
from .rollup_cue_design import ARMS, ATTEMPTS, DECISIONS, MODEL
from .rollup_cue_mirrors import mirrors
from .rollup_cue_score import aggregate
from .rollup_cue_trial import LANE, RETRYABLE, evaluate, prepare


class _Audit(ReadOnlyLedger):
    def __init__(self, root, batch, closed_unix):
        # The v64 constructor requires exactly its own three-lane 2,504-slot
        # roster. Use only the independent v65 registry and the receipt reader.
        self.root = root
        self.allowed = batch.allowed
        self.completed = set()
        self.members = set()
        self.unresolved = {}
        self.attempts = Counter()
        self.last = {MODEL: batch.binding["released_unix"]}
        self.end = closed_unix

    def _record(self, name):
        record = super()._record(name)
        if name.startswith("results/"):
            self.terminal = _timestamp(record["utc"])
            check(self.terminal <= self.end, "Terminal after closure")
        return record

    def _attempt(self, req, identity, ordinal, earliest):
        meta, event, wake = super()._attempt(req, identity, ordinal, earliest)
        check(meta["network_error"] is None and type(meta["http_status"]) is int
              and (meta["http_status"] == 200 if wake is None else meta["http_status"] in RETRYABLE),
              "Attempt with an unresolved delivery or unauthorized retry")
        check(meta["completed_unix"] <= self.end and _timestamp(meta["completed_utc"]) <= self.terminal,
              "Attempt after closure")
        return meta, event, wake

    def __call__(self, req):
        reply = self.read(LANE, req)
        check(self.attempts[LANE] + DECISIONS - len(self.completed) <= ATTEMPTS,
              "Insufficient reserve for scheduled decisions")
        self.last[MODEL] = max(self.last[MODEL], self.terminal - 1e-6)
        return reply


def reconstruct(root, source, expected, *, closed_unix):
    check(isfinite(closed_unix) and closed_unix > source.released_unix, "Invalid closure")
    check(not root.is_symlink() and not (root/"operator-request-repair-v1.json").exists(),
          "Unexpected repair or root")
    batch = prepare(source)
    check(canonical(batch.binding) == canonical(expected), "Unverified input commitment")
    audit = _Audit(root, batch, closed_unix)
    audit.checkpoint(LANE, "binding", expected)
    seen = set(batch.previous_ids)
    panels = {i: {arm: {} for arm in ARMS} for i in range(1, 33)}
    attempts, retries = [], []
    for job in batch.jobs:
        row, call = evaluate(audit, job, seen)
        audit.checkpoint(LANE, row["slot"], row)
        panel = panels[row["owner"]][row["arm"]]
        cell = tuple(row["cell"])
        check(cell not in panel, "Repeated history and condition")
        panel[cell] = row["result"]
        events = call["physical_attempts"]
        attempts.extend(events)
        retries.extend(events[:-1])
    audit.finish()
    check(len(audit.completed) == DECISIONS and not audit.unresolved
          and len(attempts) == audit.attempts[LANE] == DECISIONS + len(retries) <= ATTEMPTS,
          "Inconsistent physical and logical totals")
    # Only the anonymous scientific summaries are publication candidates. Transport
    # totals include failed attempts once and are kept in the private archive.
    transport = dict(all_attempts=_totals(attempts), failures=_totals(retries),
                     by_error=dict(Counter(a["status"] for a in retries)))
    return dict(science=aggregate(source.groups, panels), descriptive_mirrors=mirrors(source.groups, panels),
                private_transport=transport)
