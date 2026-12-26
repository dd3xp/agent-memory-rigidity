"""Exact planning examples for the three reversed-price comparisons per admitted writer.

No pilot frequencies enter these alternatives. A shared history changes the distribution
of responses, not the original assignment scheme or its analysis.
"""

from fractions import Fraction
from functools import lru_cache
from math import comb

HIT = Fraction(1, 20)
TARGET = Fraction(4, 5)
OPPORTUNITIES = 3


@lru_cache(None, typed=True)
def favorable(positive, negative):
    """Apply the original positive-direction decision to a hypothetical complete table."""
    if not (type(positive) is int and type(negative) is int and min(positive, negative) >= 0):
        raise ValueError("Expected counts of discordant pairs")
    if positive <= negative:
        return False
    different = positive + negative
    extreme = 2 * sum(comb(different, k) for k in range(negative+1))
    return extreme * HIT.denominator <= (1 << different) * HIT.numerator


def sixths(net, reverse):
    """Probabilities in sixths: positive, negative, equal. Equality includes both hits."""
    if type(net) is not int or type(reverse) is not int:
        raise ValueError("Use integer units of one sixth")
    weights = net + reverse, reverse, 6 - net - 2*reverse
    if min(weights) < 0:
        raise ValueError("Invalid probabilities")
    return weights


def chance(histories, net, reverse, mode):
    """Average the *unchanged* pairwise decision over specified hypothetical sign tables."""
    if type(histories) is not int or histories < 0:
        raise ValueError("Expected an admission count")
    block = {"independent_pairs": 1, "shared_sign": OPPORTUNITIES}.get(mode)
    if not block:
        raise ValueError("Unknown dependence scenario")
    up, down, tie = sixths(net, reverse)
    if histories == 0:
        return None
    draws = histories * OPPORTUNITIES // block
    weight = 0
    for a in range(draws+1):
        for b in range(draws-a+1):
            if favorable(a*block, b*block):
                equal = draws-a-b
                ways = comb(draws, a) * comb(draws-a, b)
                weight += ways * up**a * down**b * tie**equal
    return Fraction(weight, 6**draws)


def first_balanced(net, reverse, mode):
    """First tested even enrollment over a bounded grid. No assumption of monotonicity."""
    for h in range(2, 25, 2):
        if chance(h, net, reverse, mode) >= TARGET:
            return h
    return None


def equal_net(histories):
    """Per history, one positive with two ties versus two positives with one negative."""
    if type(histories) is not int or histories <= 0:
        raise ValueError("No contrast")
    return favorable(histories, 0), favorable(2*histories, histories)
