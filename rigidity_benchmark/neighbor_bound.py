"""Necessary number of two-edit additions when widening the volume prototype.

Drop volume geometry completely. Any impossibility on the relaxed family holds
for each volume test with the same amount, tariffs, anchors and symmetries.
"""
from collections import Counter
from itertools import combinations, product
import json

from .volume_information import OLD, FIRST, SECOND, RATES

AMOUNT = tuple("".join("1" if i in (a, b, j) else "0" for i in range(7))
               for a, b in combinations(range(5), 2) for j in (5, 6))
FREE = tuple(k for k in AMOUNT if k not in (OLD, FIRST, SECOND))


def cost(plan, rates):
    return 28 - sum(v if bit == "1" else -v for bit, v in zip(plan, rates, strict=True))


def nearby(plan):
    return sum(x != y for x, y in zip(plan, OLD, strict=True)) == 2


def profile(rates):
    # A/B may be sorted. F/G occur exclusively, so only the difference matters.
    a, b, c, d, e, f, g = rates
    if c != e or not a <= b < c < d or f >= g:
        return None
    if cost(OLD, rates) != 34 or cost(FIRST, rates) != 22:
        return None
    return a, b, c, d, g-f


def families():
    for a, b, c, d, f, g in product(range(-3, 4), repeat=6):
        rates = (a, b, c, d, c, f, g)
        key = profile(rates)
        if key is not None:
            yield key, rates


def bounds(rates):
    """Relax the residual four-plan feasibility requirement as well."""
    far = Counter(cost(p, rates) for p in FREE if not nearby(p))
    total = Counter(cost(p, rates) for p in FREE)
    if set(total)-{24, 26, 28, 30, 32}:
        raise ValueError("Unexpected unanchored costs")
    # Symmetry around 28 must also hold for the set difference.
    unchanged = far[28] + 2*sum(min(far[c], far[56-c]) for c in (24, 26))
    candidates = []
    for a, b in product(range(6), repeat=2):
        spec = {24: a, 32: a, 26: b, 30: b, 28: 10-2*a-2*b}
        if all(0 <= n <= total[c] for c, n in spec.items()):
            candidates.append(sum(max(n-far[c], 0) for c, n in spec.items()))
    return unchanged, min(candidates)


def study():
    counts = Counter()
    results = {}
    for key, rates in families():
        counts[key] += 1
        answer = bounds(rates)
        if results.setdefault(key, answer) != answer:
            raise ValueError("Cost profile did not identify the same bound")
    rows = [dict(profile=k, tariff_count=counts[k], max_additions_no_new_two_edit=v[0],
                 min_two_edit_additions_for_ten=v[1]) for k, v in sorted(results.items())]
    return dict(relaxation_only=True, model_calls=0, tariff_count=sum(counts.values()),
                prototype_profile=profile(RATES), profiles=rows)


if __name__ == "__main__":
    print(json.dumps(study(), indent=2, sort_keys=True))
