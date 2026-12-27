"""Counterfactual finite inspection. This is not a replay or scoring rule for v55."""

from fractions import Fraction
from itertools import product
from math import comb
import json

from .schedule_offers import LOOKUP, Market, require


def visit_value(env, inspected):
    """Expected direct minus inspected cost, looking at a simple random subset once."""
    n = env.width
    require(n > 0 and type(inspected) is int and 1 <= inspected <= n)
    if not env.changed:
        return Fraction(-LOOKUP)
    miss = Fraction(comb(n-env.low_count, inspected), comb(n, inspected))
    premium = Fraction(inspected, n)
    # The best sample price if below standing saves 3, plus 1 when the unique 14 is present.
    return 3*(1-miss)+premium-LOOKUP


def mean_cost_by_tiers(env, inspected):
    """Independent enumeration of each possible minimum incl. fallback by subset multiplicity."""
    require(type(inspected) is int and 1 <= inspected <= env.width)
    remaining = env.width
    total = charge = 0
    for rate, count in sorted(env.bands()):
        ways = comb(remaining, inspected)-comb(remaining-count, inspected)
        total += ways
        charge += min(rate, env.old)*ways
        remaining -= count
    require(remaining == 0 and total == comb(env.width, inspected))
    return Fraction(charge, total)+LOOKUP


def switch(env):
    require(env.width > 0)
    return next((h for h in range(1, env.width+1) if visit_value(env, h) > 0), None)


def rational(x):
    return [x.numerator, x.denominator]


def audit():
    strata, tested = [], 0
    for n, k in product((40, 160, 320), (2, 8)):
        env = Market(n, k, True)
        for changed in (True, False):
            other = Market(n, k, changed)
            for h in range(1, n+1):
                require(visit_value(other, h) == other.old-mean_cost_by_tiers(other, h))
                tested += 1
        h = 16
        gap = visit_value(env, h)
        rows = dict(alternatives=n, low=k, fraction=rational(Fraction(k, n)),
                    cheaper_threshold=switch(env), fixed_count=h,
                    probability_low=rational(1-Fraction(comb(n-k, h), comb(n, h))),
                    probability_best=rational(Fraction(h, n)),
                    old_minus_lookup=rational(gap),
                    cost_of_always_direct=rational(max(gap, Fraction(0))),
                    cost_of_always_lookup=rational(max(-gap, Fraction(0))),
                    best_first="lookup" if gap > 0 else "direct" if gap < 0 else "tie",
                    full_access_gap=rational(visit_value(env, n)))
        strata.append(rows)
    return dict(synthetic=True, model_calls=0, values_verified=tested, strata=strata)


if __name__ == "__main__":
    print(json.dumps(audit(), sort_keys=True, indent=2))
