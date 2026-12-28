"""Account for an interrupted v65 ledger without ranking, sending or resuming.

The custodian authenticates the cold manifest, release, process exit and lock
release separately. The counts below must agree with that external observation.
Unsupported or ambiguous file layouts require separate diagnosis.
"""

from collections import Counter
from dataclasses import dataclass
from math import isfinite

from research.build_reuse import canonical, digest
from .awm64_join import _totals
from .awm64_ledger import ReadOnlyLedger, _timestamp, check
from .durable_native import utc
from .rollup_cue_design import ATTEMPTS, DECISIONS, MODEL
from .rollup_cue_ledger import _Audit
from .rollup_cue_trial import LANE, RETRYABLE, evaluate, prepare


@dataclass(frozen=True)
class Stop:
    closed_unix: float
    exit_code: int
    intents: int
    receipts: int
    terminals: int
    checkpoints: int

    def validate(self, release):
        check(type(self.exit_code) is int and self.exit_code != 0
              and isfinite(self.closed_unix) and self.closed_unix > release, "Not an interrupted exit")
        check(all(type(x) is int for x in (self.intents, self.receipts, self.terminals, self.checkpoints))
              and 0 <= self.checkpoints < DECISIONS
              and 0 <= self.terminals - self.checkpoints <= 1
              and self.terminals <= self.receipts <= self.intents <= ATTEMPTS
              and self.intents - self.receipts <= 1, "Invalid stop counters")


def _known_retry(meta, wake):
    return (meta["network_error"] is None and meta["http_status"] in RETRYABLE
            and meta["provider"].get("error") == "http" and wake is not None)


def _last_state(meta, wake, seen):
    status = meta["http_status"]
    provider = meta["provider"]
    if status is None:
        return "no_http_status"
    if meta["network_error"] is not None:
        # A partial 503 can have a calculated retry time. The live sender
        # forbids a second attempt without a complete read.
        return "incomplete_read"
    if status != 200:
        return "retryable_http_stop" if _known_retry(meta, wake) else "other_http_stop"
    if "error" in provider:
        return "unusable_reply"
    key = provider.get("id")
    check(provider.get("model") == MODEL and provider.get("reported_effort") in (None, "high")
          and isinstance(key, str) and key and key not in seen, "Untrusted response before terminal")
    return "response_without_terminal"


RECOVERY_SECONDS = 604800


class _Partial(_Audit):
    """Use the complete verifier for the committed prefix only."""

    def __init__(self, root, batch, stop):
        super().__init__(root, batch, stop.closed_unix)
        self.release = self.last[MODEL]
        self.events = []
        self.errors = Counter()
        self.first = None

    def _account(self, ordinal, meta, event):
        status, error = meta["http_status"], meta["network_error"]
        check(status is None or type(status) is int and 100 <= status < 600, "HTTP status")
        check(error is None or isinstance(error, str) and error, "Transport error")
        check(meta["started_unix"] > self.release and meta["completed_unix"] <= self.end
              and _timestamp(meta["completed_utc"]) <= self.end, "Attempt outside window")
        if ordinal == 1:
            self.first = meta["started_unix"]
        check(meta["started_unix"] - self.first <= RECOVERY_SECONDS, "Wait outside recovery window")
        if error is None and status is not None and status != 200:
            self.errors[status] += 1
        self.events.append(event)

    def _attempt(self, req, identity, ordinal, earliest):
        meta, event, wake = super()._attempt(req, identity, ordinal, earliest)
        self._account(ordinal, meta, event)
        return meta, event, wake

    def _request(self, req, count):
        slot = req.slot
        base = f"requests/{slot}"
        identity = dict(slot=slot, model=req.model, request_sha256=req.sha256,
                        payload_sha256=req.payload_sha256)
        if count or (self.root/(base + ".body")).exists():
            body = self._bytes(base + ".body")
            check(len(body) <= 32768 and body == req.wire_bytes() and digest(body) == req.payload_sha256,
                  "Changed terminal request")
        if count or (self.root/(base + ".json")).exists():
            check(base + ".body" in self.members, "Missing prepared body")
            header = dict(identity, kind=req.kind, path=req.path, content_sha256=req.content_sha256,
                          effort_requested="high", **self.allowed[slot])
            check(self._bytes(base + ".json") == canonical(header) + b"\n", "Unbound request metadata")
        return identity

    def _open_intent(self, base, identity, ordinal, earliest):
        stamp = self._record(base + ".started")
        start = _timestamp(stamp["utc"])
        check(earliest - 1e-6 <= start <= self.end + 1e-6
              and (ordinal == 1 or start - self.first <= RECOVERY_SECONDS + 1e-6)
              and canonical(stamp) == canonical(dict(identity, ordinal=ordinal, utc=utc(start))),
              "Invalid unmatched intent")
        if (self.root/(base + ".response")).exists():
            self._bytes(base + ".response")
            return "raw_without_receipt"
        return "intent_without_receipt"

    def tail(self, req, count, unmatched, seen):
        check(0 <= count <= ATTEMPTS - DECISIONS + len(self.completed) + 1 - len(self.events),
              "Unissued decisions no longer reserved")
        identity = self._request(req, count)
        earliest = self.last[MODEL]
        for ordinal in range(1, count + 1):
            if unmatched and ordinal == count:
                base = f"attempts/{req.slot}.attempt-{ordinal}"
                return self._open_intent(base, identity, ordinal, earliest)
            meta, event, wake = ReadOnlyLedger._attempt(self, req, identity, ordinal, earliest)
            self._account(ordinal, meta, event)
            if ordinal == count:
                return _last_state(meta, wake, seen)
            check(_known_retry(meta, wake), "Send after an uncertain or disallowed attempt")
            earliest = max(wake, self.last[MODEL])
        return "between_decisions"


def inspect_interruption(root, source, expected, *, stop):
    """Private transport counts only. No action table, score or permission to retry."""
    stop.validate(source.released_unix)
    repair = root/"operator-request-repair-v1.json"
    check(not repair.exists() and not repair.is_symlink()
          and all(p.is_dir() and not p.is_symlink() for p in
                  (root, root/"requests", root/"attempts", root/"results", root/"suite", root/"suite"/LANE)),
          "Not an original cue ledger")
    batch = prepare(source)
    check(canonical(expected) == canonical(batch.binding), "Changed trial binding")
    audit = _Partial(root, batch, stop)
    audit.checkpoint(LANE, "binding", expected)
    seen = set(batch.previous_ids)
    for index, job in enumerate(batch.jobs[:stop.terminals]):
        row, _ = evaluate(audit, job, seen)
        if index < stop.checkpoints:
            audit.checkpoint(LANE, row["slot"], row)

    unmatched = stop.intents - stop.receipts
    tail_count = stop.intents - len(audit.events)
    if stop.terminals > stop.checkpoints:
        check(tail_count == 0, "Dispatch without checkpoint")
        state = "terminal_without_checkpoint"
    else:
        request = batch.jobs[stop.terminals][0]
        state = audit.tail(request, tail_count, unmatched, seen)

    audit.finish()
    check(len(audit.events) == stop.receipts == len({e["receipt_sha256"] for e in audit.events})
          and len(audit.completed) == stop.terminals, "Inconsistent cold counts")
    issued = stop.terminals + int(tail_count > 0)
    # Charge the intent against the cap even if the client might never have
    # reached the network. Never fabricate a receipt or a token total for it.
    return dict(state=state, checkpointed=stop.checkpoints, issued_uncommitted=issued-stop.checkpoints,
                unissued=DECISIONS-issued, budget_debits=stop.intents, repeat_intents=stop.intents-issued,
                unmatched_intents=unmatched, complete_http_errors=dict(audit.errors),
                recorded_attempts=_totals(audit.events))
