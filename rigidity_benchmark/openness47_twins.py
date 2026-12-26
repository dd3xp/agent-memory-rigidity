"""Offline twin construction. No histories, model adapters or real outcomes are read."""
from collections import Counter
from copy import deepcopy

from . import openness47_design as wide


def swap_job(job, names, mask):
    """Move only volumes between rows with the same amount and prices."""
    if type(mask) is not int or mask not in (1, 2, 3):
        raise ValueError("Select at least one of the two exchanges")
    other = deepcopy(job)
    by_name = {r["stream"]: r for r in other["streams"]}
    if set(by_name) != set(names) or len(by_name) != len(names) or len(names) != 7:
        raise ValueError("Invalid roster")
    rename = {s: s for s in names}
    for bit, pos in ((1, 0), (2, 2)):
        if mask & bit:
            x, y = names[pos:pos+2]
            a, b = by_name[x], by_name[y]
            if a["amount"] != b["amount"] or a["prices"] != b["prices"]:
                raise ValueError("Unmatched rows")
            a["volume"], b["volume"] = b["volume"], a["volume"]
            rename[x], rename[y] = y, x
    return other, tuple(sorted(names).index(rename[n]) for n in sorted(names))


def _profile(choices, a, b):
    def distance(x, y):
        return sum(i != j for i, j in zip(x, y, strict=True))
    return Counter((cost, distance(k, a), distance(k, b)) for k, cost in choices.items())


def _audit_pair(base, original, similar, perm, a, b):
    def move(bits):
        return "".join(bits[i] for i in perm)
    if (move(a) != a or move(b) != b
            or {move(k): c for k, c in original.items()} != similar
            or _profile(original, a, b) != _profile(similar, a, b)
            or len(original) != base):
        raise ValueError("Changed solution geometry")
    return len(original.keys()-similar.keys())


def _replacements(g, mask):
    a, b = (wide.display(x, g["names"]) for x in (wide.A, wide.B))
    replaced = {}
    previous = set()
    for width in wide.WIDTHS:
        seen = None
        for changed in (False, True):
            job = wide.task(g, item=dict(width=width, changed=changed))
            twin, perm = swap_job(job, g["names"], mask)
            original = wide.feasible(job)
            similar = wide.feasible(twin)
            count = _audit_pair(width, original, similar, perm, a, b)
            if seen is None:
                seen = set(similar)
                replaced[width] = count
            elif seen != set(similar) or replaced[width] != count:
                raise ValueError("Change of price altered the feasible set")
        if not previous < seen:
            raise ValueError("Nested solutions lost")
        previous = seen
    return replaced


def qualification(plan):
    """Inspect all three transformations on every planned block, including failures."""
    wide.allowed_slots(plan)
    histograms = {w: Counter() for w in wide.WIDTHS}
    shared = Counter()
    for g in plan["schedule"]:
        outcomes = [_replacements(g, m) for m in (1, 2, 3)]
        for w, counts in histograms.items():
            counts[max(x[w] for x in outcomes)] += 1
        shared[sum(x[8] > 0 and x[16] > 0 for x in outcomes)] += 1
    return dict(
        blocks=len(plan["schedule"]), transforms_per_block=3, price_conditions=2,
        model_calls=0, simulated_only=True,
        by_width=[dict(width=w, blocks_with_changed_solutions=sum(v.values())-v[0],
                       best_replacement_counts=[dict(solutions=k, blocks=n) for k, n in sorted(v.items())])
                  for w, v in histograms.items()],
        simultaneous_at_8_and_16=[dict(transforms=k, blocks=n) for k, n in sorted(shared.items())],
        blocks_with_common_transform=sum(shared.values())-shared[0])
