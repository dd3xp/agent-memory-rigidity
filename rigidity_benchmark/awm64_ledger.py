"""Read-only transport audit for the v64 study, including nonterminal timeout evidence."""

from collections import Counter
from datetime import datetime, timedelta
import json
from math import isfinite

from research.build_reuse import canonical, digest
from .awm64_design import LIMITS, MODELS, allowed_slots
from .durable_native import normalize, retry_delay, utc
from .native_codec import attempt_projection, decode
from .runner import Reply


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def _timestamp(text):
    moment = datetime.fromisoformat(text)
    check(moment.utcoffset() == timedelta(0), "Non-UTC receipt")
    return moment.timestamp()


def _retry_boundary(meta, ordinal):
    """The adapter computes the wake-up before sampling the completion clock."""
    when = meta["retry_at_unix"]
    start, end = meta["started_unix"], meta["completed_unix"]
    first = retry_delay(meta["provider"], meta["headers"], start, ordinal)
    if first is None:
        check(when is None, "Unauthorized retry time")
    else:
        last = retry_delay(meta["provider"], meta["headers"], end, ordinal)
        check(when is not None and last is not None and isfinite(when)
              and start + first - 1e-5 <= when <= end + last + 1e-5, "Invalid retry time")
    return when


class ReadOnlyLedger:
    """Rebuild requests from the assigned plan before decoding any provider bytes."""

    def __init__(self, root, plan):
        self.root = root
        self.allowed = allowed_slots(plan)
        self.members = set()
        self.completed = set()
        self.unresolved = {}
        self.attempts = Counter()
        self.last = {}

    def _bytes(self, name):
        path = self.root / name
        check(name not in self.members and path.is_file() and not path.is_symlink(),
              "Missing or duplicate evidence")
        self.members.add(name)
        return path.read_bytes()

    def _record(self, name):
        data = self._bytes(name)
        record = json.loads(data)
        check(canonical(record) + b"\n" == data, "Noncanonical receipt")
        return record

    def _attempt(self, req, identity, ordinal, earliest):
        base = f"{req.slot}.attempt-{ordinal}"
        stamp = self._record(f"attempts/{base}.started")
        meta = self._record(f"attempts/{base}.json")
        start, end = meta["started_unix"], meta["completed_unix"]
        check(isfinite(start) and isfinite(end) and earliest <= start <= end
              and utc(start) == meta["started_utc"]
              and _timestamp(meta["completed_utc"]) + 1e-6 >= end, "Attempt clock or order")
        intent = dict(identity, ordinal=ordinal, utc=utc(start))
        check(canonical(stamp) == canonical(intent), "Unbound send intent")
        check(all(meta[k] == val for k, val in identity.items()) and meta["kind"] == req.kind
              and type(meta["ordinal"]) is int and meta["ordinal"] == ordinal,
              "Unbound physical request")
        check(meta["raw_response"] == base + ".response", "Foreign response path")
        raw = self._bytes(f"attempts/{base}.response")
        provider = normalize(req.kind, meta["http_status"], meta["headers"], raw,
                             meta["network_error"], decoder=getattr(req, "decode_response", decode))
        check(meta["raw_sha256"] == digest(raw) and canonical(provider) == canonical(meta["provider"]),
              "Raw response or interpretation mismatch")
        if meta["http_status"] is None:
            check(not raw and not meta["headers"], "Inconsistent missing HTTP status")
        projected = attempt_projection(provider, digest(canonical(meta) + b"\n"))
        self.last[req.model] = end
        return meta, projected, _retry_boundary(meta, ordinal)

    def read(self, lane, req, *, timeout=False):
        slot = req.slot
        check(slot in self.allowed and slot not in self.completed and slot not in self.unresolved,
              "Unknown or reused logical request")
        expected = self.allowed[slot]
        check(expected["lane"] == lane and expected["model"] == MODELS[lane] == req.model
              and req.kind == "google", "Wrong model or lane")
        identity = dict(slot=slot, model=req.model, request_sha256=req.sha256,
                        payload_sha256=req.payload_sha256)
        metadata = dict(identity, kind=req.kind, path=req.path, content_sha256=req.content_sha256,
                        effort_requested="high")
        metadata.update(expected)
        check(self._bytes(f"requests/{slot}.json") == canonical(metadata) + b"\n", "Request metadata")
        body = self._bytes(f"requests/{slot}.body")
        check(len(body) <= 32768 and body == req.wire_bytes() and digest(body) == req.payload_sha256,
              "Request bytes differ from frozen input")

        if timeout:
            check(lane != "fee" and expected["phase"] == "evaluation", "Unexpected interruption")
            count = 1
        else:
            result = self._record(f"results/{slot}.json")
            count = len(result["receipt_paths"])
            receipts = [f"{slot}.attempt-{i+1}.json" for i in range(count)]
            terminal = dict(identity, receipt_paths=receipts, status=result["status"], utc=result["utc"])
            check(count > 0 and result == terminal, "Wrong terminal binding")

        earliest = self.last.get(req.model, 0)
        attempts = []
        check(self.attempts[lane] + count <= LIMITS[lane], "Physical budget exceeded")
        for ordinal in range(1, count + 1):
            meta, event, wake = self._attempt(req, identity, ordinal, earliest)
            attempts.append(event)
            self.attempts[lane] += 1
            if ordinal < count:
                check("error" in meta["provider"] and wake is not None, "Unapproved extra attempt")
                earliest = max(wake, self.last[req.model])

        provider = meta["provider"]
        check(wake is None, "Outstanding scheduled retry")
        if timeout:
            check(meta["http_status"] is None and meta["network_error"] == "TimeoutError"
                  and provider.get("error") == "TimeoutError"
                  and not (self.root / "results" / (slot + ".json")).exists(), "Wrong timeout boundary")
            self.unresolved[slot] = tuple(attempts)
            return None

        check("error" not in provider and provider.get("model") == req.model and provider.get("id")
              and provider.get("reported_effort") in (None, "high")
              and provider["status"] == result["status"]
              and _timestamp(result["utc"]) + 1e-6 >= self.last[req.model], "Bad terminal identity")
        self.completed.add(slot)
        return Reply(req.model, provider["status"], provider.get("response"), tuple(attempts),
                     provider["id"], provider.get("reported_effort"))

    def checkpoint(self, lane, name, value):
        check(self._bytes(f"suite/{lane}/{name}.json") == canonical(value) + b"\n",
              "Reconstructed checkpoint mismatch")

    def finish(self):
        found = set()
        for folder in ("requests", "attempts", "results", "suite"):
            path = self.root / folder
            check(path.is_dir() and not path.is_symlink(), "Nonstandard ledger folder")
            for entry in path.rglob("*"):
                check(not entry.is_symlink() and (entry.is_file() or entry.is_dir()),
                      "Nonstandard ledger entry")
                if entry.is_file():
                    found.add(entry.relative_to(self.root).as_posix())
        check(found == self.members, "Unattributed, missing or late evidence")
