"""Reconstruct a v64 interrupted batch from authenticated files with no writable adapter."""

from research.build_reuse import canonical, digest
from . import awm64_fee as fees
from . import awm64_trial as trial
from .awm64_design import MODELS
from .awm64_ledger import ReadOnlyLedger, check
from .openness47_score import verify
from .price44_trial import decide


def schedule(groups):
    """Round-robin blocks, retaining the original order within each block."""
    for offset in range(0, 32, 4):
        for group in groups:
            for item in group["sequence"][offset:offset + 4]:
                yield group, item


def _rebuild_main(ledger, lane, groups, before_timeout, after_first=None):
    model = MODELS[lane]
    audit, histories, rows = [], [], []

    def adapter(req):
        return ledger.read(lane, req)

    for group in groups:
        history = trial.learn(group, model, adapter, audit)
        ledger.checkpoint(lane, f"history-{group['owner']:02}", history)
        histories.append(history)
        if after_first and len(histories) == 1:
            after_first()
    frozen = trial.freeze(groups, histories, model)
    ledger.checkpoint(lane, "freeze", dict(requests=frozen, histories=digest(canonical(histories))))
    by_writer = {h["owner"]: h for h in histories}
    check(len(by_writer) == 32, "Incomplete practice histories")
    unknown, unopened = [], []
    for group, item in schedule(groups):
        slot = item["slot"]
        if unknown:
            unopened.append(slot)
            continue
        req, _ = trial.heldout(group, by_writer[group["owner"]], item, model)
        check(frozen[slot] == req.sha256, "Frozen held-out request mismatch")
        if len(rows) == before_timeout:
            ledger.read(lane, req, timeout=True)
            unknown.append(slot)
            continue
        action = decide(adapter, req, audit)
        verify(action, req.content["job"])
        row = dict(owner=group["owner"], slot=slot, result=action)
        ledger.checkpoint(lane, slot, row)
        rows.append(row)
    data = dict(histories=histories, rows=rows, audit=audit)
    if before_timeout is None:
        check(len(rows) == 1024, "Incomplete main lane")
        ledger.checkpoint(lane, "complete", data)
    else:
        check(len(rows) == before_timeout and len(unknown) == 1, "Interruption not reproduced")
    check(len(rows) + len(unknown) + len(unopened) == 1024, "Incomplete main partition")
    return data, dict(unknown=unknown, unopened=unopened)


def _rebuild_fee(ledger, groups):
    # Replay the unmodified conditional second-decision policy. A skipped decision
    # has no attempt, so the fee lane cannot use a fixed two-per-job count.
    def adapter(req):
        return ledger.read("fee", req)

    data = trial.lane_run(ledger.root / "suite", "fee", groups, adapter, replay=True)
    histories = data["histories"]
    for hist in histories:
        ledger.checkpoint("fee", f"history-{hist['owner']:02}", hist)
    ledger.checkpoint("fee", "freeze", dict(requests=fees.freeze(groups, histories),
                                           histories=digest(canonical(histories))))
    for row in data["rows"]:
        ledger.checkpoint("fee", row["slot"], row)
    ledger.checkpoint("fee", "complete", data)
    return data


def reconstruct(root, plan, *, timeouts):
    """Verify all three lanes before returning any outcomes.

    The caller pins the original source, seed, plan, owners and evidence manifest.
    Timeouts must be independently diagnosed first. Their values are the numbers
    of completed held-out jobs before a single response-less first attempt.
    Acquisition or fee interruptions, missing receipts and extra sends fail closed.
    """
    check(set(plan) == set(MODELS) and timeouts and set(timeouts) <= {"main31", "main35"}
          and all(type(n) is int and 0 <= n < 1024 for n in timeouts.values()),
          "Unsupported interruption")
    ledger = ReadOnlyLedger(root, plan)
    reports, partitions, counts = {}, {}, {}

    def check_fee():
        reports["fee"] = _rebuild_fee(ledger, plan["fee"])

    for lane in ("main31", "main35"):
        callback = check_fee if lane == "main35" else None
        reports[lane], partitions[lane] = _rebuild_main(
            ledger, lane, plan[lane], timeouts.get(lane), callback)
    ledger.finish()
    seen = set()
    for lane, report in reports.items():
        calls = report["audit"]
        pending = partitions.get(lane, {}).get("unknown", [])
        attempts = sum(len(c["physical_attempts"]) for c in calls)
        attempts += sum(len(ledger.unresolved[s]) for s in pending)
        check(attempts == ledger.attempts[lane], "Unbalanced physical ledger")
        for call in calls:
            slot = call["slot"]
            check(slot not in seen and ledger.allowed[slot]["lane"] == lane, "Duplicate audit row")
            seen.add(slot)
        counts[lane] = dict(resolved=len(calls), unresolved=len(pending), physical=attempts,
                            histories=len(report["histories"]), evaluations=len(report["rows"]),
                            unopened=len(partitions.get(lane, {}).get("unopened", [])))
    check(seen == ledger.completed and len(ledger.unresolved) == len(timeouts), "Unbalanced decision ledger")
    return dict(reports=reports, partitions=partitions, unresolved=ledger.unresolved, counts=counts)
