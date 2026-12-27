"""Recover the unique valid old plan from the same numeric fields as a facts reader.

Only the public runner constructs jobs from a schedule. The enumerator takes a
visible job, never a schedule, stream permutation, note, outcome or answer key.
"""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
INPUTS = ("release-v47-openness", "release-v48-crossed-notes")
STREAMS = "ABCDEFG"
ORDERS = ("replay_then_filter", "filter_then_replay")


def outcomes(job):
    """Generate amount, volume and work in canonical stream-ID order."""
    rows = sorted(job["streams"], key=lambda r: r["stream"])
    if [row["stream"] for row in rows] != list(STREAMS):
        raise ValueError("Expected seven distinct visible streams")
    for bits in product((0, 1), repeat=len(rows)):
        amount = volume = price = 0
        for row, bit in zip(rows, bits, strict=True):
            amount += bit * row["amount"]
            volume += bit * row["volume"]
            price += row["prices"][ORDERS[bit]]
        yield "".join(map(str, bits)), (amount, volume, price)


def feasible(job, amount, volume):
    return amount == job["target"] and abs(volume - job["center"]) <= job["tolerance"]


def compatible(fact):
    """Reconstruct possible submitted actions, including a rejected submission."""
    job = fact["job"]
    totals = fact["totals"]
    if totals is None:
        if fact["accepted"] or fact["cost"] != 0:
            raise ValueError("Inconsistent absent action")
        return set()
    matches = {bits for bits, (a, v, p) in outcomes(job)
               if feasible(job, a, v) == fact["accepted"] and p == fact["cost"]
               and a == totals["amount"] and v == totals["volume"]}
    if not matches:
        raise ValueError("Inconsistent old feedback")
    return matches


def candidates(job):
    """Field ablations, conditional on a successful solution to this job.

    The two totals and the bill in these ablations are those of the unique
    valid plan. Actual unsuccessful attempts must use compatible() instead.
    """
    menu = dict(outcomes(job))
    valid = {b for b, (a, v, _) in menu.items() if feasible(job, a, v)}
    if len(valid) != 1:
        raise ValueError("Old job does not identify one valid solution")
    old, = valid
    amount, volume, price = menu[old]
    return {
        "amount_target": {b for b, (a, _, _) in menu.items() if a == amount},
        "volume_window": {b for b, (_, v, _) in menu.items()
                          if abs(v - job["center"]) <= job["tolerance"]},
        "both_constraints": valid,
        "constraints_and_totals": {b for b in valid if menu[b][:2] == (amount, volume)},
        "constraints_totals_and_price": {b for b in valid if menu[b] == (amount, volume, price)},
        "price_only": {b for b, (_, _, p) in menu.items() if p == price},
        "volume_total_and_price": {b for b, (_, v, p) in menu.items() if (v, p) == (volume, price)},
    }


def histogram(sizes):
    counts = Counter(sizes)
    if not counts or min(counts) < 1:
        raise ValueError("Missing common valid solution")
    return {str(k): counts[k] for k in sorted(counts)}


def describe(pairs):
    """The same old plan must work for both practice jobs in each history."""
    if not pairs:
        raise ValueError("No historical job pairs")
    data = [(candidates(first), candidates(second)) for first, second in pairs]
    return {
        "histories": len(pairs),
        "jobs": 2 * len(pairs),
        "per_job": {k: histogram(len(one[k]) for pair in data for one in pair) for k in data[0][0]},
        "shared_across_jobs": {k: histogram(len(a[k] & b[k]) for a, b in data) for k in data[0][0]},
    }


def public_projection():
    from rigidity_benchmark.openness47_design import task

    result = {}
    for study in INPUTS:
        raw = (HERE.parents[1] / study / "plan.json").read_bytes()
        plan = json.loads(raw)
        if plan["study"] != study:
            raise ValueError("Wrong schedule")
        # v48 gives the very same two jobs to both authors within each history.
        pairs = [(task(g, old=0), task(g, old=1)) for g in plan["schedule"]]
        result[study] = dict(plan_sha256=sha256(raw).hexdigest(), **describe(pairs))
    return result


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(HERE.parents[3]))
    if public_projection() != json.loads((HERE / "counts.json").read_bytes())["public_geometry"]:
        raise SystemExit("History projection mismatch")
    print("v47/v48 public practice geometry verified")
