"""Prospective sample size for the proposed main matrix. No model or result I/O."""
from functools import lru_cache
from math import comb, fsum

from rigidity_benchmark.schedule_offers import require

MODELS = 4
ENVIRONMENTS = 3
MATERIALS = 4
CELLS = MODELS * ENVIRONMENTS
# Holm's first primary threshold is 0.04/12 = 1/300.
DIVISOR = 25 * CELLS
BLOCK = 8
RESERVE = 96


@lru_cache(maxsize=None)
def critical(discordant, divisor=DIVISOR):
    """Largest minority count with exact two-sided binomial p <= 1/divisor."""
    require(type(discordant) is int and discordant >= 0 and type(divisor) is int and divisor > 1)
    total = 0
    for k in range(discordant // 2 + 1):
        total += comb(discordant, k)
        if 2 * divisor * total > 2**discordant:
            return k - 1
    raise AssertionError("A balanced split cannot reject")


def _mass(n, k, p):
    return comb(n, k) * p**k * (1-p)**(n-k)


def favorable(n, harm, reverse, missing=0, divisor=DIVISOR):
    """Probability of rejection in the harm direction at the first Holm step.

    Conditional on a fixed number of unavailable histories, independent of
    behavior, all unavailable signs are set to reverse. Known non-deliveries
    contribute no jointly delivered switch. The delivery gates are separate.
    """
    q = harm + reverse
    require(type(n) is int and type(missing) is int and 0 <= missing <= n <= 512)
    require(0 <= harm <= q <= 1)
    if not q:
        return 0.
    observed = n-missing
    terms = []
    for d in range(observed+1):
        allowed = critical(d+missing, divisor) - missing
        if allowed >= 0:
            conditional = fsum(_mass(d, k, reverse/q) for k in range(allowed+1))
            terms.append(_mass(observed, d, q) * conditional)
    return fsum(terms)


def proposed_n(available):
    """Both a 10-point complete and a 12.5-point adverse scenario must reach 80%."""
    require(type(available) is int and available >= 0)
    for n in range(BLOCK, min(512, available-RESERVE)+1, BLOCK):
        if favorable(n, .15, .05) >= .80 and favorable(n, .175, .05, (n+99)//100) >= .80:
            return n
    raise ValueError("No design meets both targets with the untouched reserve")


def budget(n):
    require(type(n) is int and n > 0 and n % BLOCK == 0)
    practice, writing, tests = 2, 2, MATERIALS * 2
    logical = n * (practice+writing+tests)
    return dict(distinct_tasks=ENVIRONMENTS*n, acquired_histories=CELLS*n,
                logical_per_cell=logical, proposed_cap_per_cell=logical + logical//9,
                evaluation_total=CELLS*n*tests, logical_total=CELLS*logical,
                proposed_cap_total=CELLS*(logical+logical//9))


def scenarios(available):
    n = proposed_n(available)
    grid = []
    for size in sorted({128, 192, n-BLOCK, n}):
        if size <= 0:
            continue
        unknown = (size+99)//100
        grid.append(dict(n=size, unknown=unknown,
                         primary=favorable(size, .15, .05),
                         primary_adverse=favorable(size, .15, .05, unknown),
                         calibration_effect=favorable(size, .175, .05),
                         calibration_adverse=favorable(size, .175, .05, unknown)))
    return dict(proposed_n=n, reserve=RESERVE, available=available, sensitivity=grid,
                budget=budget(n))


if __name__ == "__main__":
    import json
    # The private overlap check also excludes historical seven-stream search tasks.
    print(json.dumps(scenarios(395), indent=2))
