"""Optional offline v48 check for the data custodians. Return group summaries only.

Use the verified archive, exposure lock and audit. This module never reads a
credential, uses a live adapter, exports text or prints individual choices.
"""
from pathlib import Path
import runpy

from rigidity_benchmark.crossed48_aggregate import aggregate
from rigidity_benchmark.crossed48_design import allowed_slots
from rigidity_benchmark.crossed48_diagnostic import _place, diagnose
from rigidity_benchmark.crossed48_trial import freeze


metrics = runpy.run_path(str(Path(__file__).with_name("transfer.py")))
ARMS = ("left", "right")


def bind(plan, report, lock, audit):
    """Rebuild all held-out bodies in memory with the same two notes in each history."""
    expected = allowed_slots(plan)
    indexed = {item["slot"]: item for item in audit}
    if (len(audit) != len(indexed) or set(indexed) != set(expected)
            or len({item["response_id"] for item in audit}) != len(audit)
            or any(not item["response_id"] or any(item[k] != v for k, v in expected[item["slot"]].items())
                   for item in audit)):
        raise ValueError("Unmatched decision identities")
    requests, pin = freeze(plan, report["histories"], report["allocation"])
    if lock != pin or pin["jobs"] != 80 or len(requests) != 400:
        raise ValueError("Unexpected v48 request lock")
    for slot, request in requests.items():
        record = indexed[slot]
        if any(getattr(request, field) != record[key] for field, key in (
            ("sha256", "request_sha256"), ("payload_sha256", "payload_sha256"),
            ("content_sha256", "content_sha256"),
        )):
            raise ValueError("Unexpected v48 exposure")


def cell(pair, outcome):
    """Input is two tasks, each with two decisions per note and a shared facts peer."""
    if len(pair) != 2 or any({k: len(v) for k, v in task.items()} !=
                             {"left": 2, "right": 2, "facts": 1} for task in pair):
        raise ValueError("Invalid paired jobs")
    return tuple(sum(int(outcome(x, task["facts"][0])) for x in task[arm])
                 for arm in ARMS for task in pair)


def costly_old(note, facts):
    old, delivered, paid = note
    return bool(old and delivered and facts[1] and paid > facts[2])


def ledger(tasks):
    """Keep failed work out of paired prices. Count each fact decision just once."""
    result = dict(jobs=len(tasks), facts_missing=0, notes_missing=0, note_failed_work=0,
                  facts_failed_work=0, jointly_delivered=0, old_losses=0, old_excess=0,
                  reverse_losses=0, reverse_excess=0, other_excess=0, other_savings=0)
    for task in tasks:
        facts, = task["facts"]
        if not facts[1]:
            result["facts_missing"] += 1
            result["facts_failed_work"] += facts[2]
        for note in task["left"] + task["right"]:
            if not note[1]:
                result["notes_missing"] += 1
                result["note_failed_work"] += note[2]
            if not note[1] or not facts[1]:
                continue
            result["jointly_delivered"] += 1
            gap = note[2] - facts[2]
            if costly_old(note, facts):
                result["old_losses"] += 1
                result["old_excess"] += gap
            elif costly_old(facts, note):
                result["reverse_losses"] += 1
                result["reverse_excess"] -= gap
            elif gap > 0:
                result["other_excess"] += gap
            elif gap < 0:
                result["other_savings"] -= gap
    return result


def analyze(blocks):
    if len(blocks) != 10:
        raise ValueError("Expected ten complete histories")

    def tasks(b, changed, width):
        return [b[changed, width, j] for j in (0, 1)]

    pairs, omitted, alignment, delivery = [], [], [], []
    for i, block in enumerate(blocks):
        low, high = [tasks(block, True, width) for width in (8, 16)]
        a, b = cell(low, costly_old), cell(high, costly_old)
        pairs.append((a, b))
        if any(not x[1] for task in low + high for row in task.values() for x in row):
            omitted.append(i)
        stable = tasks(block, False, 16)
        old = cell(stable, lambda n, f: n[0] and n[1] and f[0] and f[1])
        delivered = cell(stable, lambda n, f: n[1])
        alignment.append(metrics["contrast"](a, old))
        delivery.append(metrics["contrast"](a, delivered))
    if len(omitted) != 1:
        raise ValueError("Unexpected delivery support")
    kept = [pair for i, pair in enumerate(pairs) if i not in omitted]
    accounts = {f"{name}_{w}": ledger([task for b in blocks for task in tasks(b, changed, w)])
                for name, changed in (("stable", False), ("repriced", True)) for w in (8, 16)}
    return {
        "repriced": metrics["compare"](pairs), "complete": metrics["compare"](kept),
        "stable_16_old_agreement": metrics["signed_summary"](alignment),
        "stable_16_delivery": metrics["signed_summary"](delivery),
        "ledger": accounts,
    }, pairs, omitted


def verify(plan, report, lock, audit, counts, diagnostic):
    bind(plan, report, lock, audit)
    if aggregate(plan, report) != counts or diagnose(plan, report, counts) != diagnostic:
        raise ValueError("Unable to reproduce v48 public results")
    groups = _place(plan, report)
    if len(groups) != 10 or any(sham for sham, _ in groups.values()):
        raise ValueError("Non-distinct sample")
    result, pairs, omitted = analyze([b for _, b in groups.values()])
    bounds = metrics["derive"](counts, diagnostic)
    if any(value not in bounds[key] for key, value in metrics["projections"](pairs, omitted)):
        raise ValueError("Mismatch with public projections")
    for label, account in result["ledger"].items():
        panel = counts["distinct"][label]
        gap = (account["old_excess"] - account["reverse_excess"]
               + account["other_excess"] - account["other_savings"])
        if (gap != panel["joint_work_difference_sum"]
                or account["jointly_delivered"] != panel["jointly_delivered_comparisons"]
                or account["facts_missing"] != panel["jobs"] - panel["facts"]["delivered"]
                or account["notes_missing"] != 4 * panel["jobs"] - panel["workflow"]["delivered"]):
            raise ValueError("Unreconciled work or delivery")
    return result
