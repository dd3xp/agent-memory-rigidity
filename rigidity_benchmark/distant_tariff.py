"""A second openness axis, with the same legal selections and same menu of prices."""
from collections import Counter
from itertools import product
import json
from pathlib import Path

from . import distant_jobs as jobs
from .distant49_design import allowed_slots

TARIFFS = {"single": (1, 1, 3, 2, 2), "multiple": (1, 1, 2, 2, 3)}


def build(group, layout, width, changed, condition):
    job = jobs.heldout(group, layout, width, changed, False)
    rows = {row["stream"]: row for row in job["streams"]}
    for i, name in enumerate(group["names"][7:]):
        value = TARIFFS[condition][i % 5]
        if (i < 5) == changed:
            value = -value
        rows[name]["prices"] = dict(zip(jobs.ORDERS, (4-value, 4+value), strict=True))
    return job


def profile(job):
    return Counter((r["amount"], *(r["prices"][k] for k in jobs.ORDERS)) for r in job["streams"])


def geometry(job):
    return [(r["stream"], r["amount"], r["volume"]) for r in job["streams"]]


def measure(group, layout, width, changed):
    plans = [build(group, layout, width, changed, name) for name in TARIFFS]
    a, b = plans
    standard = jobs.heldout(group, layout, width, changed, False)
    if not geometry(a) == geometry(b) == geometry(standard) or profile(a) != profile(b):
        raise ValueError("Different rows or price inventory")
    allowed = jobs.options(standard)
    core = jobs.options(jobs.heldout(group, layout, 4, changed, False))
    old = frozenset(group["names"][i] for i in (0, 1, 5))
    relaxed = [jobs.options(x, False) for x in plans]
    if (len(relaxed[0]) != 145 or relaxed[0].keys() != relaxed[1].keys()
            or Counter(relaxed[0].values()) != Counter(relaxed[1].values())):
        raise ValueError("Different amount-only alternatives")
    results = {}
    for label, spec in zip(TARIFFS, plans, strict=True):
        prices = jobs.options(spec)
        if (prices.keys() != allowed.keys() or len(prices) != width
                or prices[old] != (74 if changed else 62)
                or any(prices[p] != core[p] for p in core)
                or (min(prices.values()), max(prices.values()), sum(prices.values())) != (62, 74, 68*width)):
            raise ValueError("Unmatched feasible selections, anchors or mean")
        expected = 1 if label == "single" else min(3, 1+jobs.WIDTHS.index(width))
        hist = Counter(prices.values())
        if hist[62] != expected or hist[74] != expected:
            raise ValueError("Unexpected extreme multiplicity")
        results[label] = {str(k): v for k, v in sorted(hist.items())}
    return results


def census(plan):
    allowed_slots(plan)
    first = None
    n = 0
    for group, layout in product(plan["schedule"], jobs.LAYOUTS):
        result = {str(w): measure(group, layout, w, False) for w in jobs.WIDTHS}
        for w in jobs.WIDTHS:
            if measure(group, layout, w, True) != result[str(w)]:
                raise ValueError("Price directions differ in multiplicity")
        if first is not None and first != result:
            raise ValueError("Layout drift")
        first = result
        n += 1
    return dict(model_calls=0, observed_behavior=False, public_roster_layouts=n,
                matched_pairs=8*n, amount_correct=145, fees=first)


if __name__ == "__main__":
    path = Path(__file__).resolve().parents[1]/"research/benchmark-results/release-v49-distant/plan.json"
    print(json.dumps(census(json.loads(path.read_bytes())), indent=2, sort_keys=True))
