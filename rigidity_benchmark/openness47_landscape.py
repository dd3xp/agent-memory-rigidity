"""Descriptive design check. No extra hypothesis test and no access to decisions."""
from collections import Counter

from .openness47_design import A, B, WIDTHS, allowed_slots, display, feasible, task


def _distance(a, b):
    return sum(x != y for x, y in zip(a, b, strict=True))


def landscape(plan):
    """Enumerate every candidate job, without selecting writers by their outcomes."""
    allowed_slots(plan)
    result = []
    for width in WIDTHS:
        distances = Counter()
        nearest = Counter()
        prices = Counter()
        variety = Counter()
        for group in plan["schedule"]:
            reference, target = [display(bits, group["names"]) for bits in (A, B)]
            changed = task(group, item=dict(width=width, changed=True))
            choices = feasible(changed)
            if len(choices) != width or choices[reference] != 34:
                raise ValueError("Unexpected old plan")
            variety[len({r["volume"] for r in changed["streams"]})] += 1
            options = [(_distance(reference, bits), price) for bits, price in choices.items()]
            distances.update(d for d, _ in options)
            prices.update(cost for _, cost in options)
            if width == 1:
                continue
            if choices[target] != 22 or _distance(reference, target) != 6:
                raise ValueError("Unexpected optimum")
            edits, charge = min((d, c) for d, c in options if c < 34)
            nearest[edits, 34-charge] += 1
        result.append(dict(
            width=width, tasks=len(plan["schedule"]),
            solutions_by_distance=[dict(edits=d, count=n) for d, n in sorted(distances.items())],
            solutions_by_charge=[dict(price=c, count=n) for c, n in sorted(prices.items())],
            nearest_improvement=[dict(edits=d, largest_saving=s, tasks=n)
                                 for (d, s), n in sorted(nearest.items())],
            distinct_volumes=[dict(values=v, tasks=n) for v, n in sorted(variety.items())]))
    return dict(population="all_candidate_jobs_at_changed_prices", arms_used=0, model_calls=0,
                descriptive_only=True, cells=result)
