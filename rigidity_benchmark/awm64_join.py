"""Offline reconciliation of a hypothetical disjoint v64 extension.

Requires two authenticated evidence sources. The caller verifies release of both
old locks, immutable archive bindings, execution identity, time reference, policy
and authorization separately. This module has no send or launch interface.
"""

from dataclasses import dataclass
import json
from math import isfinite
import re
from typing import Callable

from research.build_reuse import canonical, digest
from .awm64_design import LIMITS, MODELS
from .awm64_interrupted import schedule
from .awm64_ledger import ReadOnlyLedger, check
from .awm64_periods import period_summary
from .awm64_roster import LOGICAL, audit
from .awm64_trial import heldout
from .native_codec import attempt_projection
from .openness47_score import verify
from .price44_trial import decide


LANE = "main31"
MODEL = MODELS[LANE]
ORIGINAL = dict(histories=32, resolved=135, physical=136, unresolved=1, evaluations=7, unopened=1016)


@dataclass(frozen=True)
class Original:
    """Authenticated parent evidence and post-exit clock, supplied by cold verification."""

    source: str
    closed_unix: float
    counts: dict
    partition: dict
    census: dict
    names: tuple
    read: Callable[[str], bytes]


def _physical(parent):
    """Cross-check old terminal identities, counting the original unknown exactly once."""
    attempts, ids = [], set()
    unknown, = parent.partition["unknown"]
    for path in parent.names:
        if not (path.startswith("attempts/") and path.endswith(".json")):
            continue
        raw = parent.read(path)
        event = json.loads(raw)
        check(event["completed_unix"] <= parent.closed_unix, "Attempt after parent closure")
        if event["model"] != MODEL:
            continue
        provider = event["provider"]
        record = attempt_projection(provider, digest(raw))
        if event["slot"] == unknown:
            check(record["status"] == "TimeoutError" and not provider.get("id")
                  and all(v is None for v in record["usage"].values()), "Unknown delivery changed")
        else:
            key = provider["id"]
            check(isinstance(key, str) and key and key not in ids, "Duplicate original response")
            ids.add(key)
        attempts.append(record)
    check(len(attempts) == ORIGINAL["physical"] and len(ids) == ORIGINAL["resolved"],
          "Mismatched original ledger")
    return attempts, ids


def _binding(parent, plan):
    """Reconstruct the private link between immutable sources, counts and original order."""
    check(isinstance(parent.source, str) and re.fullmatch("[0-9a-f]{64}", parent.source)
          and isfinite(parent.closed_unix) and parent.closed_unix > 0, "Original boundary")
    check(parent.counts[LANE] == ORIGINAL and parent.counts["main35"]["evaluations"] == 1024
          and parent.counts["fee"]["evaluations"] == 80, "Unexpected parent boundary")
    census = audit(plan, LANE, parent.counts, parent.partition, parent.names, parent.read)
    check(canonical(census) == canonical(parent.census), "Parent census disagrees")
    places = parent.partition["unopened"]
    check(census["content"]["disjoint_singletons"] == len(places)
          and census["unknown_content_matches"] == 0, "Unresolved input collision")
    sequence = list(schedule(plan[LANE]))
    gap = sequence[7][1]
    check(gap["changed"] is False and gap["width"] > 1 and
          places == [item["slot"] for _, item in sequence[8:]], "Unexpected interruption")
    budget = census["budget"]
    check(budget["lane_logical_left"] == len(places) <= budget["lane_physical_left"],
          "Not enough original capacity")
    return dict(original=parent.source, plan=digest(canonical(plan)), closed_unix=parent.closed_unix,
                partition=digest(canonical(parent.partition)), model=MODEL,
                freeze=digest(parent.read("suite/main31/freeze.json")), budget=budget)


def _totals(events):
    totals = {}
    for name in ("input_tokens", "output_tokens", "reasoning_tokens"):
        values = [e["usage"][name] for e in events]
        known = [n for n in values if n is not None]
        check(all(type(n) is int and n >= 0 for n in known), "Invalid usage")
        totals[name] = dict(reported=sum(known) if known else None, unknown=len(values)-len(known))
    return dict(attempts=len(events), tokens=totals)


def _settle(budget, previous, ids, calls):
    logical = len(calls)
    later_ids = [c["response_id"] for c in calls]
    check(all(isinstance(x, str) and x for x in later_ids)
          and len(ids | set(later_ids)) == len(ids) + logical, "Repeated extension response")
    later = [a for c in calls for a in c["physical_attempts"]]
    retries = [a for c in calls for a in c["physical_attempts"][:-1]]
    check(all(c["physical_attempts"] for c in calls) and
          logical == budget["lane_logical_left"] == ORIGINAL["unopened"]
          and logical + len(ids) + 1 == LOGICAL[LANE], "Logical coverage")
    all_events = previous + later
    check(len(previous) == ORIGINAL["physical"] and len(later) <= budget["lane_physical_left"]
          and len(all_events) <= LIMITS[LANE]
          and budget["batch_physical_spent"] + len(later) <= sum(LIMITS.values()),
          "Combined physical budget")
    check(len({e["receipt_sha256"] for e in all_events}) == len(all_events), "Reused attempt receipt")
    return dict(terminal=len(ids) + logical, unresolved=1, unopened=0,
                physical_by_model=_totals(all_events), extension=_totals(later),
                original_including_timeout=_totals(previous), extension_retries=_totals(retries),
                combined_batch_physical=budget["batch_physical_spent"] + len(later))


def reconcile(plan, parent, root):
    """Reconstruct a complete unopened suffix in isolation. Never write either source.

    Both inputs must have passed independent archive and ownership checks. The
    child contains a binding and new checkpoints only. A second interruption
    or any other discrepancy requires separate assessment.
    """
    binding = _binding(parent, plan)
    previous, ids = _physical(parent)
    groups = plan[LANE]
    ledger = ReadOnlyLedger(root, plan)
    ledger.checkpoint(LANE, "binding", binding)
    ledger.last[MODEL] = parent.closed_unix
    ledger.attempts[LANE] = len(previous)
    histories = [json.loads(parent.read(f"suite/main31/history-{g['owner']:02}.json")) for g in groups]
    owners = {h["owner"]: h for h in histories}
    frozen = json.loads(parent.read("suite/main31/freeze.json"))["requests"]
    sequence = list(schedule(groups))
    slots = [item["slot"] for _, item in sequence]
    original = [json.loads(parent.read(f"suite/main31/{s}.json")) for s in slots[:7]]
    allowed = set(parent.partition["unopened"])
    ledger.allowed = {s: ledger.allowed[s] for s in allowed}
    calls, rows = [], []
    for group, item in sequence[8:]:
        slot = item["slot"]
        req, _ = heldout(group, owners[group["owner"]], item, MODEL)
        check(req.slot == slot and req.sha256 == frozen[slot], "Changed extension assignment")
        answer = decide(lambda r: ledger.read(LANE, r), req, calls)
        verify(answer, req.content["job"])
        row = dict(owner=group["owner"], slot=slot, result=answer)
        ledger.checkpoint(LANE, slot, row)
        rows.append(row)
    ledger.finish()
    check(ledger.completed == allowed and not ledger.unresolved and
          [c["slot"] for c in calls] == slots[8:], "Disjoint coverage")
    costs = _settle(binding["budget"], previous, ids, calls)
    check(ledger.attempts[LANE] == costs["physical_by_model"]["attempts"], "Ledger totals")
    panel = period_summary(groups, histories, original, rows,
                           unknown=parent.partition["unknown"], unopened=[])
    check(panel["bounds"]["observed"] == 1023 and panel["bounds"]["unknown"] == 1,
          "Unsupported combined panel")
    return dict(costs=costs, panel=panel, complete_batch=False, dispatch_allowed=False)
