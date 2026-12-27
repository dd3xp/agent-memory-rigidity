"""Offline menu control. Change item ranks without changing any accepted order's bill."""

from itertools import product
import json
from pathlib import Path

from . import pick52_design as design


SOURCE = Path("research/benchmark-results/release-v52-three-picks/plan.json")
CUES = ("extreme", "interior")


def quote_rows(family, changed, many, cue):
    """Build an alternative menu on the same numerical choices, before display permutation."""
    if cue not in CUES or type(changed) is not bool or type(many) is not bool:
        raise ValueError("Invalid menu condition")
    original = design.roster(family, changed, many)
    # The isolated choices at index 6 in A and index 11 in C co-occur.
    # Shift their fees in opposite directions. All old and neighbour prices stay fixed.
    t, a = (7, 5) if cue == "extreme" else (9, 4)
    fees = (
        [8, 6] + [t]*4 + [10-t] + [18-t-a]*5,
        [8, 6] + [2]*5 + [t]*5,
        [8, 6] + [a if many else a-2]*4 + [a] + [10-t if many else 12-t]*4 + [t],
    )
    return [[[delta, fee if changed else 12-fee]
             for (delta, _), fee in zip(rows, prices, strict=True)]
            for rows, prices in zip(original, fees, strict=True)]


def minima(rows):
    def indices(group):
        best = min(p for _, p in group)
        return [i for i, (_, p) in enumerate(group) if p == best]
    return set(product(*(indices(group) for group in rows)))


def beyond_old(rows, changed):
    """How many distractors are dearer than the old item, or cheaper at stable prices?"""
    return [sum((p > group[0][1]) if changed else (p < group[0][1]) for _, p in group[1:])
            for group in rows]


def compare(family, changed, many):
    original = design.roster(family, changed, many)
    menus = [quote_rows(family, changed, many, cue) for cue in CUES]
    original_bills, left, right = map(design.evaluate, [original, *menus])
    require = design.require
    require(all(0 < price < 12 for rows in menus for group in rows for _, price in group))
    for rows in menus:
        require(all(x[:2] == y[:2] for x, y in zip(rows, original, strict=True)))
    require([beyond_old(m, changed) for m in menus] == [[0, 0, 0], [4, 5, 1]])
    require(all(left[k][0] == right[k][0] == v[0] for k, v in original_bills.items()))
    changed_bills = {k for k, v in left.items() if v != right[k]}
    require(len(changed_bills) > 0)
    cheapest = list(map(minima, menus))
    if changed:
        require(cheapest[0] == cheapest[1] and len(cheapest[0]) == 20)
    else:
        require(cheapest[0] == {design.OLD} and len(cheapest[1]) == 20)
    require(len({sum(v for _, v in table.values()) for table in (original_bills, left, right)}) == 1)

    result = []
    for w, limit in zip(design.WIDTHS, family["limits"], strict=True):
        eligible = {k for k, (delta, _) in original_bills.items() if abs(delta) <= limit}
        require(len(eligible) == w and not eligible & changed_bills)
        require(all(left[k] == right[k] == original_bills[k] for k in eligible))
        hits = [len(keys & eligible) for keys in cheapest]
        require(hits == ([0, 0] if changed else [1, 0]))
        bills = [original_bills[k][1] for k in eligible]
        result.append(dict(solutions=w, old=original_bills[design.OLD][1], best=min(bills),
                           optimal=bills.count(min(bills)), independent_minimum_hits=hits))
    return dict(changed=changed, many=many, altered_rejection_bills=len(changed_bills),
                independent_minimum_counts=list(map(len, cheapest)),
                minimum_submission_bills=[min(p for _, p in d.values()) for d in (left, right)],
                maximum_submission_bills=[max(p for _, p in d.values()) for d in (left, right)],
                panels=result)


def qualify(plan):
    design.allowed_slots(plan)
    families = plan["schedule"]
    tables = [[compare(g, c, m) for c, m in product((False, True), repeat=2)] for g in families]
    design.require(all(t == tables[0] for t in tables))
    return dict(model_calls=0, numerical_families=len(tables), candidates=12**3,
                cases=len(tables)*len(design.CELLS), order=list(CUES), tables=tables[0])


if __name__ == "__main__":
    print(json.dumps(qualify(json.loads(SOURCE.read_bytes())), indent=2, sort_keys=True))
