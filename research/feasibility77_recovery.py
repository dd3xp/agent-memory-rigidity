"""Read-only v77 admission checks on the native transport's immutable evidence.

Call inspect_slot for a stopped writer only. Count a saved send intent as spent
even when no HTTP answer exists. This module cannot dispatch a request.
"""
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from math import isfinite
import re

from research.build_reuse import digest
from research.check_feasibility77 import check
from rigidity_benchmark.durable_native import NativeArchive, normalize, retry_delay
from rigidity_benchmark.feasibility77_pairs import MODEL
from rigidity_benchmark.structure72_split import get

LOGICAL = 64 * 11
RETRIES = 64
RECOVERABLE = {429, 500, 502, 503, 504}


@dataclass(frozen=True)
class Boundary:
    state: str
    attempts: int
    not_before: float | None = None


def count_environment(boundaries):
    """Account separately for first sends and retries in one environment."""
    check(len(boundaries) == LOGICAL, "one entry for every assigned position")
    counts = Counter()
    for slot, edge in boundaries.items():
        check(re.fullmatch(r"formal-[0-9]{4}", slot) and 1 <= int(slot[-4:]) <= LOGICAL, "slot")
        check(edge.state in {"unsent", "unknown", "terminal", "backoff", "review", "received"}, "state")
        n = edge.attempts
        check(type(n) is int and n >= 0 and (n == 0) == (edge.state == "unsent"), "intent count")
        counts["first"] += int(n > 0)
        counts["retries"] += max(0, n - 1)
        counts["physical"] += n
        counts[edge.state] += 1
    check(counts["retries"] <= RETRIES and counts["physical"] <= LOGICAL + RETRIES, "budget exceeded")
    counts["remaining_retries"] = RETRIES - counts["retries"]
    return dict(counts)


def retry_ready(boundaries, slot, now):
    """Whether a previously verified HTTP error has both time and budget clearance."""
    counts = count_environment(boundaries)
    step = boundaries[slot]
    return (step.state == "backoff" and counts["remaining_retries"] > 0 and
            step.not_before is not None and now >= step.not_before)


def inspect_slot(root, req):
    """Check exact request ownership, ordinal, body, original raw bytes and wait deadline."""
    slot = req.slot
    check(req.kind == "google" and req.model == MODEL and re.fullmatch("formal-[0-9]{4}", slot), "scope")
    check(1 <= int(slot[-4:]) <= LOGICAL and len(req.wire_bytes()) <= 32768, "slot or size")
    attempts = root / "attempts"
    records = {p.name for p in attempts.glob(slot + ".*")}
    terminal = root / "results" / (slot + ".json")
    body = root / "requests" / (slot + ".body")
    metadata = body.with_suffix(".json")
    if body.exists():
        check(body.read_bytes() == req.wire_bytes(), "changed request bytes")
    if metadata.exists():
        item = get(metadata)
        check(body.is_file() and item["model"] == MODEL and item["slot"] == slot, "request owner")
        check(item["kind"] == req.kind and item["path"] == req.path and item["effort_requested"] == "high",
              "request route")
        check((item["request_sha256"], item["payload_sha256"], item["content_sha256"]) ==
              (req.sha256, req.payload_sha256, req.content_sha256), "request identity")
    if not records:
        check(not terminal.exists(), "terminal without evidence")
        return Boundary("unsent", 0)
    n = sum(name.endswith(".started") for name in records)
    check(metadata.is_file() and 0 < n <= RETRIES + 1, "bad attempt count")
    deadline = None
    for i in range(1, n+1):
        stem = f"{slot}.attempt-{i}"
        intent = stem + ".started"
        check(intent in records, "noncontiguous attempts")
        records.remove(intent)
        start = get(attempts / intent)
        binding = dict(slot=slot, ordinal=i, model=MODEL, request_sha256=req.sha256, payload_sha256=req.payload_sha256)
        check(all(start[k] == v for k, v in binding.items()), "send identity")
        start_time = datetime.fromisoformat(start["utc"])
        check(start_time.tzinfo is not None, "missing time zone")
        if deadline is not None:
            check(start_time.timestamp() + 1e-6 >= deadline, "premature retry intent")
        receipt, response = stem + ".json", stem + ".response"
        if receipt not in records:
            check(i == n and not terminal.exists() and records <= {response}, "unexpected tail")
            return Boundary("unknown", n)
        check(response in records, "no raw evidence")
        records.difference_update({receipt, response})
        meta = get(attempts / receipt)
        check(all(meta[k] == v for k, v in binding.items()) and meta["kind"] == req.kind, "reply identity")
        check(meta["raw_response"] == response, "response owner")
        raw = (attempts / response).read_bytes()
        check(digest(raw) == meta["raw_sha256"], "changed response")
        t0, t1 = meta["started_unix"], meta["completed_unix"]
        check(isfinite(t0) and isfinite(t1) and t0 <= t1 and (deadline is None or t0 >= deadline), "early retry")
        check(abs(start_time.timestamp() - t0) < 1e-6, "intent time")
        status, headers = meta["http_status"], meta["headers"]
        decoded = normalize(req.kind, status, headers, raw, meta["network_error"], decoder=req.decode_response)
        check(decoded == meta["provider"], "native decode")
        if status in RECOVERABLE and decoded.get("error") == "http" and not meta["network_error"]:
            delay = retry_delay(decoded, headers, t1, i)
            deadline = meta["retry_at_unix"]
            if delay is None and deadline is None:
                check(i == n and not terminal.exists() and not records, "unusable wait header")
                return Boundary("review", n)
            # DurableNative serializes its computed deadline immediately before completed_unix.
            check(deadline is not None and isfinite(deadline) and t0 < deadline
                  and abs(t1 + delay - deadline) <= 0.1, "bad wait deadline")
            if i == n:
                check(not terminal.exists() and not records, "failed terminal decision")
                return Boundary("backoff", n, deadline)
            continue
        check(i == n and not records and meta["retry_at_unix"] is None, "unpermitted repeated delivery")
        if decoded.get("error"):
            check(not terminal.exists(), "error recorded as success")
            return Boundary("unknown" if status in (None, 200) else "review", n)
        check(decoded.get("model") == MODEL and decoded.get("id") and
              decoded.get("reported_effort") in (None, "high"), "provider identity")
        if not terminal.exists():
            return Boundary("received", n)
        result = get(terminal)
        check(result["slot"] == slot and len(result["receipt_paths"]) == n, "unaccounted attempts")
        NativeArchive(root)(req)
        return Boundary("terminal", n)
    raise ValueError("incomplete history")
