"""Offline counterfactual only: choosing an edit before seeing its continuations."""
from collections import Counter
from fractions import Fraction
from itertools import product
import json
from pathlib import Path

from . import distant_alternatives as base
from . import distant_jobs as jobs
from . import distant_profile as errors
from . import distant_revisions as revisions
from .distant49_design import allowed_slots


def neighbors(prices, radius=4):
    if radius not in (2, 4, 6):
        raise ValueError("Unexpected edit radius")
    return {p: tuple(q for q in prices if prices[q] < prices[p] and len(p ^ q) <= radius)
            for p in prices}


def mean(values):
    return sum(values, Fraction(0)) / len(values)


def report(hit, gap):
    return dict(optimal=str(hit), mean_excess=str(gap))


def recovery(prices, start, radius=4):
    """Compare uniform next edits with an optimal continuation after one uniform edit."""
    edges = neighbors(prices, radius)
    floor, = base.minima(prices)
    low = prices[floor]
    first = edges[start] or (start,)
    best = prices.copy()
    mass = {p: (Fraction(p == floor), Fraction(prices[p]-low)) for p in prices}
    local_best = {floor}
    rows = []
    for h in range(1, 7):
        after = Counter(best[p]-low for p in first)
        optimistic = report(Fraction(after[0], len(first)), mean([best[p]-low for p in first]))
        best = {p: min(best[q] for q in qs) if qs else best[p] for p, qs in edges.items()}
        mass = {p: tuple(mean(xs) for xs in zip(*(mass[q] for q in qs))) if qs else mass[p]
                for p, qs in edges.items()}
        # All lowest-price next moves must work. No tie breaking by label.
        local_best = {p for p, qs in edges.items() if p == floor or
                      (qs and base.minima({q: prices[q] for q in qs}) <= local_best)}
        rows.append(dict(edits_allowed=h, best_excess=best[start]-low,
                         greedy_guaranteed=start in local_best,
                         first_uniform_then_best=optimistic,
                         every_edit_uniform=report(*mass[start]),
                         first_moves_by_best_excess={str(k): v for k, v in sorted(after.items())}))
    return dict(first_choices=len(edges[start]), horizons=rows)


def compare(a, b):
    left, right = jobs.options(a), jobs.options(b)
    old, = base.minima(left)
    if (left.keys() != right.keys() or any(left[p]+right[p] != 136 for p in left)
            or (left[old], right[old], min(right.values())) != (62, 74, 62)
            or set(right.values()) - set(range(62, 75, 2))):
        raise ValueError("Price or feasibility control failed")
    res = recovery(right, old)
    if not res["horizons"][1]["greedy_guaranteed"] or neighbors(left)[old]:
        raise ValueError("Greedy or stable anchor drift")
    return dict(feasible=len(right), stable_old_excess=0, changed_old_excess=12,
                three_edits_exact_paths=revisions.cheaper_paths(right, 4)[old][3], **res)


def per_layout(group, layout):
    ladder = [compare(*(jobs.heldout(group, layout, w, changed, False)
                        for changed in (False, True))) for w in jobs.WIDTHS]
    for i, item in enumerate(ladder):
        n = 2+4*i
        one, two, three, four = item["horizons"][:4]
        if (item["feasible"] != 4+16*i or item["first_choices"] != n
                or one["first_moves_by_best_excess"] != {"2": 1, "10": 1, **({"8": n-2} if i else {})}
                or two["first_uniform_then_best"] != report(Fraction(1, n), Fraction(2*n+(2 if i else 6), n))
                or three["first_uniform_then_best"] != report(Fraction(n-1, n), Fraction(4 if i else 10, n))
                or four["first_uniform_then_best"]["optimal"] != ("1" if i else "1/2")):
            raise ValueError("First-choice control changed")

    def pair(make):
        variants = (make(group, layout, fee) for fee in (False, True))
        out = [compare(a, b) for a, b in zip(*variants, strict=True)]
        if len(out) != 2 or any(row["feasible"] != 28 for row in out):
            raise ValueError("Wrong matched control")
        return out

    return dict(ladder=ladder, fixed_row_values=pair(revisions.matched_jobs),
                matched_signed_errors=pair(errors.variants))


def census(plan):
    allowed_slots(plan)
    prototype = None
    count = 0
    for group, layout in product(plan["schedule"], jobs.LAYOUTS):
        summary = per_layout(group, layout)
        if prototype is not None and summary != prototype:
            raise ValueError("Instance or layout effect")
        prototype = summary
        count += 1
    return dict(source="public numerical tasks only", model_calls=0, observed_actions=False,
                roster_layouts=count, edit_radius=4, charge="terminal plan only",
                rule="strict improvement among feasible plans, stop if no cheaper neighbor",
                **prototype)


if __name__ == "__main__":
    path = Path(__file__).resolve().parents[1]/"research/benchmark-results/release-v49-distant/plan.json"
    print(json.dumps(census(json.loads(path.read_bytes())), indent=2, sort_keys=True))
