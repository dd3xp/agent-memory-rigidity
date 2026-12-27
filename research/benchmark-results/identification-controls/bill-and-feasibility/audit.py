"""Conditional old-route identification. Only the public scheduled jobs are read."""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))

from rigidity_benchmark import crossed48_design as crossed
from rigidity_benchmark import openness47_design as wide
from rigidity_benchmark.price44_request import execute_plan


STUDIES = {
    wide.STUDY: ("openness-v47.json", 32, (1, 2, 8, 16)),
    crossed.STUDY: ("crossed-notes-v48.json", 10, (8, 16)),
}
ORDERS = ("replay_then_filter", "filter_then_replay")
ACTIONS = tuple("".join(row) for row in product("01", repeat=7))


def require(value, message):
    if not value:
        raise ValueError(message)


def lines(job):
    ordered = sorted(job["streams"], key=lambda r: r["stream"])
    require([r["stream"] for r in ordered] == list("ABCDEFG"), "Unmatched stream IDs")
    return ordered


def prices(job):
    rates = tuple(tuple(r["prices"][k] for k in ORDERS) for r in lines(job))
    require(all(type(p) is int and 1 <= p <= 7 for row in rates for p in row), "Invalid price")
    return rates


def charge(rates, bits):
    return sum(row[int(x)] for row, x in zip(rates, bits, strict=True))


def possible_bills(rates, paid):
    """No amounts, volumes, feasibility, new tariff or historical action supplied."""
    return {b for b in ACTIONS if charge(rates, b) == paid}


def feasible(job):
    """Use just the current amount and volume fields. Ignore its rates."""
    rows = lines(job)
    result = set()
    for b in ACTIONS:
        selected = [r for r, x in zip(rows, b, strict=True) if x == "1"]
        if (sum(r["amount"] for r in selected) == job["target"]
                and abs(sum(r["volume"] for r in selected) - job["center"]) <= job["tolerance"]):
            result.add(b)
    return result


def joint_candidates(rates, paid, current):
    """Condition explicitly on continued feasibility of the old action."""
    return possible_bills(rates, paid) & feasible(current)


def engine(job):
    """Cross-check both projections against all 128 original environment transitions."""
    outcomes = {b: execute_plan(job, b, "submitted") for b in ACTIONS}
    valid = {b: entry["cost"] for b, entry in outcomes.items() if entry["delivered"]}
    tariff = prices(job)
    require(set(valid) == feasible(job), "Feasible set drift")
    require(all(entry["cost"] == charge(tariff, b) for b, entry in outcomes.items()),
            "Price drift")
    return valid


def tariff_change(before, after):
    if before == after:
        return "stable"
    if tuple((y, x) for x, y in before) == after:
        return "reversed"
    raise ValueError("Neither unchanged nor reversed")


def history(group):
    """Simulate successful practice bills. This never substitutes for a failed submission."""
    old = [wide.task(group, old=i) for i in range(2)]
    solutions = [engine(job) for job in old]
    require(len(solutions[0]) == 1 and solutions[0] == solutions[1], "No common unique plan")
    route, = solutions[0]
    tariff = prices(old[0])
    require(tariff == prices(old[1]), "Practice prices differ")
    return route, tariff, solutions[0][route]


def cells(study, group):
    """Collapse repeated exposures to one job per history, tariff, width and twin."""
    twin = study == crossed.STUDY
    jobs = {}
    multiplicity = Counter()
    for item in group["sequence"]:
        job = crossed.job(group, item) if twin else wide.task(group, item=item)
        key = item["width"], item["changed"], item["twin"] if twin else 0
        require(jobs.setdefault(key, job) == job, "A cell contains different jobs")
        multiplicity[key] += 1
    keys = set(product(STUDIES[study][2], (False, True), range(2 if twin else 1)))
    require(set(jobs) == keys and set(multiplicity.values()) == {5 if twin else 2},
            "Unexpected panel or assignment count")
    return jobs


def describe(group, study):
    old, tariff, bill = history(group)
    paid = possible_bills(tariff, bill)
    require(bill == 22 and len(paid) == 10 and all(sum(t) == 8 for t in tariff),
            "Practice price or support changed")
    snapshots = {}
    rows = []
    for (width, changed, twin), job in cells(study, group).items():
        label = tariff_change(tariff, prices(job))
        require(label == ("reversed" if changed else "stable"), "Unexpected displayed prices")
        options = engine(job)
        require(len(options) == width and old in options, "Old plan no longer feasible")
        matches = joint_candidates(tariff, bill, job)
        require(matches == paid.intersection(options) == {old}, "Independent intersection mismatch")
        require(all(cost == (56 - charge(tariff, key) if changed else charge(tariff, key))
                    for key, cost in options.items()), "Price identity failed")
        eligible = set(options)
        require(snapshots.setdefault((width, twin), eligible) == eligible, "Repricing changed graph")
        lo, hi = min(options.values()), max(options.values())
        low = [b for b in options if options[b] == lo]
        high = [b for b in options if options[b] == hi]
        require(width == 1 or (lo, hi) == (22, 34), "Unexpected opportunity cost")
        require(options[old] - lo == (12 if changed and width > 1 else 0), "Unexpected regret")
        rows.append((width, label, dict(
            cells=1,
            old_bill_candidates=len(paid),
            current_candidates=len(options),
            conditional_candidates=len(matches),
            identifies_practice=int(matches == {old}),
            uniquely_cheapest=int(low == [old]),
            uniquely_most_expensive=int(high == [old]),
            regret=options[old] - lo,
        )))
    return rows


def load_panel(study):
    protocol, size, _ = STUDIES[study]
    registry = json.loads((ROOT / "research/protocols" / protocol).read_bytes())
    data = (HERE.parents[1] / study / "plan.json").read_bytes()
    digest = sha256(data).hexdigest()
    require(registry["plan_sha256"] == digest, "Numerical plan mismatch")
    plan = json.loads(data)
    groups = plan["schedule"]
    require(registry["study"] == plan["study"] == study and len(groups) == size
            and sorted(g["owner"] for g in groups) == list(range(1, size + 1)), "Wrong panel")
    return groups, digest


def project(study):
    groups, digest = load_panel(study)
    strata = defaultdict(Counter)
    for group in groups:
        for width, label, row in describe(group, study):
            strata[width, label].update(row)
    rows = []
    for (width, tariff), counts in sorted(strata.items()):
        n = counts["cells"]
        fields = ("old_bill_candidates", "current_candidates", "conditional_candidates", "regret")
        # The design checks in describe() hold for each cell before aggregation.
        per_job = {k: counts[k] // n for k in fields}
        rows.append(dict(width=width, tariff=tariff, cells=n, per_job=per_job,
                         identifies_practice=counts["identifies_practice"],
                         uniquely_cheapest=counts["uniquely_cheapest"],
                         uniquely_most_expensive=counts["uniquely_most_expensive"]))
    return dict(histories=len(groups), input_sha256=digest, practice_jobs=2 * len(groups),
                cells=sum(r["cells"] for r in rows), strata=rows)


def results():
    import runpy
    controls = runpy.run_path(str(HERE / "controls.py"))
    return {
        "kind": "Post hoc design check and synthetic examples. No new model decisions.",
        "assumption": "The old successful action remains feasible in the current job.",
        "studies": {study: project(study) for study in STUDIES},
        "synthetic": controls["exercise"](prices, joint_candidates),
    }


if __name__ == "__main__":
    if results() != json.loads((HERE / "counts.json").read_bytes()):
        raise SystemExit("Published projections have changed")
    print("Practice bills, later eligibility and synthetic controls verified")
