"""Change practice quotes without changing any complete plan's totals."""
from copy import deepcopy
from functools import lru_cache
from random import Random

from . import feasibility77_design as base

FIXTURE_SEED = "redistribution-v78-offline-only"
BOUNDS = ((5, 35), (3, 17))


def positions(domain, job):
    """Every complete order uses one row from each of the five positions."""
    rows = job[base.FIELDS[domain]]
    if domain == "schedule":
        return [slot - 1 for slot, *_ in rows]
    depth = {"S": 0}
    for i, layer in enumerate(job["layers"], 1):
        depth.update(dict.fromkeys(layer, i))
    return [depth[x] for x, *_ in rows]


def _offsets(values, lower, upper, rng):
    """Find two distinct nonzero shifts per position, balancing both sums."""
    choices = []
    for first, second in values:
        options = [(a, b) for a in range(lower - min(first), upper - max(first) + 1)
                   for b in range(lower - min(second), upper - max(second) + 1)
                   if a and b and a != b]
        if not options:
            return None
        rng.shuffle(options)
        choices.append(options)
    order = sorted(range(5), key=lambda i: len(choices[i]))
    last = set(choices[order[-1]])

    @lru_cache(None)
    def complete(i, left, right):
        if i == 4:
            return [(left, right)] if (left, right) in last else None
        for a, b in choices[order[i]]:
            rest = complete(i + 1, left - a, right - b)
            if rest is not None:
                return [(a, b), *rest]
        return None

    solution = complete(0, 0, 0)
    if solution is not None:
        shifts = dict(zip(order, solution, strict=True))
        return [shifts[i] for i in range(5)]
    return None


def redistribute(domain, family, seed, index):
    """Return a new panel, or None if the original bounds prevent a shift."""
    panel = deepcopy(family)
    practices = panel["practice"]
    levels = positions(domain, practices[0])
    rows = [job[base.FIELDS[domain]] for job in practices]
    for col, (low, high) in enumerate(BOUNDS, 2):
        rng = Random(f"redistribution-v78/{domain}/{seed}/{index}/{col}")
        values = [[[r[col] for r, k in zip(table, levels, strict=True) if k == i]
                   for table in rows] for i in range(5)]
        shifts = _offsets(values, low, high, rng)
        if shifts is None:
            return None
        for j, table in enumerate(rows):
            for row, level in zip(table, levels, strict=True):
                row[col] += shifts[level][j]
    return panel


def candidate(domain, seed, index):
    """The base and its transformed panel always share all four test tasks."""
    if not isinstance(seed, str) or not seed:
        raise ValueError("Missing generation seed")
    original = base.make_family(domain, "redistribution-v78/" + seed, index)
    return original, redistribute(domain, original, seed, index)
