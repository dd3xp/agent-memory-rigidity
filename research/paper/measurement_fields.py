"""Which release-v64 comparisons survive deleting order/history links?

Run python -B -m research.paper.measurement_fields from the repository root.
Uses the public job generator and anonymous counts. It never reconstructs a
solver transcript. Feasible count pairs describe information loss, not sampling
uncertainty or predictions about how a solver would respond.
"""
import json
from collections import Counter
from itertools import product
from pathlib import Path

from research.paper.exchange_guard import enumerate_plans
from rigidity_benchmark import awm64_design as design
from rigidity_benchmark import openness47_design as jobs

AGGREGATES = (Path(__file__).resolve().parents[1] / "benchmark-results" /
              "release-v64-awm-main" / "main-aggregates.json")
MODEL = "gemini-3.5-flash-lite"
WIDTHS = (2, 8, 16)
LOW, HIGH = 22, 34


def require(condition, message):
    if not condition:
        raise ValueError(message)


def audit_jobs(groups):
    """Count how many seven-bit plans map to each endpoint bill."""
    summary = Counter()
    collisions = Counter()
    for group in groups:
        old, best = (jobs.display(x, group["names"]) for x in (jobs.A, jobs.B))
        for practice in (0, 1):
            require(enumerate_plans(jobs.task(group, old=practice)) == {old: LOW},
                    "Non-unique historical plan")
            summary["practice_jobs"] += 1
        for width in WIDTHS:
            job = jobs.task(group, item=dict(width=width, changed=True))
            feasible = enumerate_plans(job)
            require(len(feasible) == width and feasible[old] == HIGH and feasible[best] == LOW,
                    "Endpoint or width drift")
            require(all(LOW < price < HIGH for v, price in feasible.items()
                        if v not in (old, best)), "Ambiguous delivered bill")
            rows = sorted(job["streams"], key=lambda r: r["stream"])
            bills = Counter(sum(r["prices"][jobs.ORDERS[int(bit)]]
                                for r, bit in zip(rows, v, strict=True)) for v in jobs.PLANS)
            require(len(set(jobs.PLANS)) == sum(bills.values()) == 2 ** len(rows),
                    "Incomplete proposal set")
            collisions[bills[LOW], bills[HIGH]] += 1
            summary["changed_multi_jobs"] += 1
    require(len(collisions) == 1, "Report bill multiplicities separately")
    low, high = next(iter(collisions))
    return dict(summary, proposals_per_job=len(jobs.PLANS), low=LOW, high=HIGH,
                proposals_at_low=low, proposals_at_high=high,
                delivered_at_low=1, delivered_at_high=1)


def possible_counts(fact_rows, old_count, joint_old=None):
    """All (best-to-old, old-to-best) counts for a two-column procedure arm.

    Rows are fact-side best, old, other delivered and missed. Every procedure
    choice delivers the old plan or the unique best plan. Enumerate the old
    column. The remaining row mass is the best column.
    """
    require(len(fact_rows) == 4 and all(k >= 0 for k in fact_rows)
            and 0 <= old_count <= sum(fact_rows), "Invalid margins")
    pairs = set()
    for z in product(*(range(min(k, old_count) + 1) for k in fact_rows)):
        if sum(z) != old_count or (joint_old is not None and sum(z[:3]) != joint_old):
            continue
        pairs.add((z[0], fact_rows[1] - z[1]))
    require(pairs, "Incompatible margins and joint bills")
    return pairs


def compare(cell, bills):
    n = cell["n"]
    f, m = (cell["totals"][arm] for arm in ("facts", "procedure"))
    require(m["delivered"] == m["old"] + m["optimal"] == n, "Not two delivered columns")
    require(m["price"] == HIGH * m["old"] + LOW * m["optimal"], "Procedure cost drift")
    rows = (f["optimal"], f["old"], f["delivered"] - f["optimal"] - f["old"],
            n - f["delivered"])
    margins = possible_counts(rows, m["old"])
    both_f, both_m, only_f, only_m, lost_f, lost_m = bills
    require(only_f == lost_m == 0 and f["price"] == both_f + lost_f
            and m["price"] == both_m + only_m, "Inconsistent bill partition")
    joint_old, remainder = divmod(both_m - LOW * f["delivered"], HIGH - LOW)
    require(remainder == 0, "Non-integral old count")
    joint = possible_counts(rows, m["old"], joint_old)

    # Only now reveal the independently published directions.
    q = cell["versus_facts"]["procedure"]
    observed = q["optimal_to_old"], q["old_to_optimal"]
    require(observed in joint and q["joint"] == f["delivered"]
            and q["excess"] == both_m - both_f, "Incompatible paired record")
    return dict(margins=margins, joint_bills=joint, paired={observed})


def combine(sets):
    totals = {(0, 0)}
    for values in sets:
        totals = {(a + x, b + y) for a, b in totals for x, y in values}
    return totals


def calculate():
    groups = design.replica()["schedule"]
    audit = audit_jobs(groups)
    model = json.loads(AGGREGATES.read_bytes())["models"][MODEL]
    assigned = model["scientific"]["assigned"]
    by_width = {}
    for width in WIDTHS:
        key = f"{width}-changed"
        cell = assigned["cells"][key]
        require(cell["n"] == len(groups), "Unequal order count")
        by_width[str(width)] = compare(cell, model["game_bills"][key]["procedure"])
    totals = {level: combine(w[level] for w in by_width.values())
              for level in ("margins", "joint_bills", "paired")}
    q = assigned["changed_multi"]["versus_facts"]["procedure"]
    require(totals["paired"] == {(q["optimal_to_old"], q["old_to_optimal"])}
            and q["from_old"] == 0 and q["to_old"] == q["optimal_to_old"],
            "Net old use cannot proxy strict switches")
    # No reverse or intermediate-to-old switch, so this net histogram
    # also counts strict switches per history for this comparison.
    hist = model["net_histograms"]["procedure"]
    require(len(hist) == 7 and sum(hist) == len(groups) and sum(hist[:3]) == 0
            and sum(i * k for i, k in enumerate(hist[3:])) == q["optimal_to_old"],
            "History histogram inconsistent")
    counts = [next(iter(w["paired"]))[0] for w in by_width.values()]
    overlap = dict(without_history_ids=[max(counts), min(len(groups), sum(counts))],
                   observed_histories=sum(hist[4:]))
    by_width["all"] = totals
    directions = {w: {k: [list(x) for x in sorted(v)] for k, v in row.items()}
                  for w, row in by_width.items()}
    return dict(model=MODEL, job_audit=audit, unit="changed multi-solution orders",
                directions=["optimal_to_old", "old_to_optimal"], possible=directions,
                history_overlap_given_paired_counts=overlap)


if __name__ == "__main__":
    print(json.dumps(calculate(), indent=2, sort_keys=True))
