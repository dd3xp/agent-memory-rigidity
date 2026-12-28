"""Offline identification bounds for a ledger-verified interrupted v64 main panel."""

from collections import Counter
from itertools import product

from . import openness47_design as design
from .awm64_design import ARMS
from .openness47_score import verify


def _check(ok):
    if not ok:
        raise ValueError("Inconsistent v64 main panel")


def _index(groups, rows, unknown, unopened):
    """Require a complete partition. The caller must verify provenance separately."""
    _check(len(groups) == len({g["owner"] for g in groups}) == 32)
    expected = set(product(design.WIDTHS, (False, True), ARMS))
    assigned = {}
    for group in groups:
        seen = set()
        for job in group["sequence"]:
            key = job["width"], job["changed"], job["arm"]
            _check(key not in seen and type(job["changed"]) is bool and job["slot"] not in assigned)
            seen.add(key)
            assigned[job["slot"]] = group, job
        _check(seen == expected)

    observed = {row["slot"]: row for row in rows}
    labels = list(observed) + list(unknown) + list(unopened)
    _check(len(observed) == len(rows) and len(labels) == len(assigned) and set(labels) == set(assigned))
    panel = {}
    for slot, row in observed.items():
        group, job = assigned[slot]
        _check(row["owner"] == group["owner"])
        action = row["result"]
        outcome = verify(action, design.task(group, item=job))
        old = action["plan"] == design.display(design.A, group["names"])
        _check(not old or outcome["delivered"])
        panel[group["owner"], job["width"], job["changed"], job["arm"]] = int(old)
    return panel


def _bounds(fact, memory):
    """An unavailable outcome may or may not match the old plan."""
    lo = (memory if memory is not None else 0) - (fact if fact is not None else 1)
    hi = (memory if memory is not None else 1) - (fact if fact is not None else 0)
    return lo, hi


def _directions(intervals):
    """Each integer inside each writer's interval is attainable, marginally per arm."""
    return {
        "plus": [sum(lower > 0 for lower, _ in intervals), sum(upper > 0 for _, upper in intervals)],
        "minus": [sum(upper < 0 for _, upper in intervals), sum(lower < 0 for lower, _ in intervals)],
        "tie": [sum(lower == upper == 0 for lower, upper in intervals), sum(lower <= 0 <= upper for lower, upper in intervals)],
    }


def _contrast(groups, panel, arm):
    widths = design.WIDTHS[1:]
    primary, quartets, intervals = Counter(), Counter(), []
    observed = Counter()
    for group in groups:
        low = high = 0
        for width in widths:
            key = group["owner"], width
            fact = panel.get((*key, True, "facts"))
            memory = panel.get((*key, True, arm))
            lo, hi = _bounds(fact, memory)
            low += lo
            high += hi
            if lo == hi:
                primary[width] += 1
                observed[lo] += 1
                if (*key, False, "facts") in panel and (*key, False, arm) in panel:
                    quartets[width] += 1
        intervals.append((low, high))

    count = sum(primary.values())
    return dict(assigned=len(groups) * len(widths), complete_pairs=count,
                available_to_old=observed[1], available_from_old=observed[-1],
                registered_net=observed[1] - observed[-1] if count == 96 else None,
                net_bounds=[sum(lower for lower, _ in intervals), sum(upper for _, upper in intervals)],
                writer_direction_bounds=_directions(intervals),
                coverage={str(w): dict(changed_pairs=primary[w], stable_changed_quartets=quartets[w])
                          for w in widths})


def panel_bounds(groups, rows, *, unknown, unopened):
    """One model at a time. Count observed terminal failures as observed responses."""
    panel = _index(groups, rows, unknown, unopened)
    return dict(observed=len(rows), unknown=len(unknown), unopened=len(unopened),
                versus_facts={arm: _contrast(groups, panel, arm) for arm in ARMS[1:]})
