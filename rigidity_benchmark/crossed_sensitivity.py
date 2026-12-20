"""Illustrative exact design sensitivity under hypothetical iid scenes, with no model calls."""
from argparse import ArgumentParser
from fractions import Fraction
from functools import lru_cache
from math import comb
from pathlib import Path

from .runner import save


def pmf(n, k, probability):
    return comb(n, k)*probability**k*(1-probability)**(n-k)


@lru_cache(maxsize=None)
def exact(m, k):
    return Fraction(sum(comb(m, j) for j in range(m+1) if abs(2*j-m) >= abs(2*k-m)), 2**m)


@lru_cache(maxsize=None)
def positive(m, p):
    return sum((pmf(m, i, p) for i in range(m+1) if 2*i > m and exact(m, i) <= Fraction(1, 20)), Fraction(0))


def enumerate_tails(n, rate, direction):
    return sum(pmf(n, m, rate)*positive(m, direction) for m in range(n+1))


def convolve(n, rate, direction):
    """Independent verification by accumulating integer weights of three possible signs."""
    signs = [(1, 0, rate*direction), (0, 1, rate*(1-direction)), (0, 0, 1-rate)]
    unit = rate.denominator*direction.denominator
    weights = [(x, y, int(p*unit)) for x, y, p in signs]
    states = {(0, 0): 1}
    for _ in range(n):
        following = {}
        for (a, b), count in states.items():
            for x, y, weight in weights:
                key = a+x, b+y
                following[key] = following.get(key, 0)+weight*count
        states = following
    if sum(states.values()) != unit**n:
        raise ValueError("Lost mass")
    return Fraction(sum(v for (a, b), v in states.items() if a > b and
                        40*sum(comb(a+b, j) for j in range(b+1)) <= 2**(a+b)), unit**n)


def sensitivity():
    scenarios = []
    for n in (8, 16, 24, 32, 40, 48, 56, 64):
        for a, b in (("3/8", "3/4"), ("1/4", "9/10"), ("1/2", "4/5"), ("1/2", "9/10")):
            rate, direction = Fraction(a), Fraction(b)
            p = enumerate_tails(n, rate, direction)
            if p != convolve(n, rate, direction):
                raise ValueError("The two exact methods disagree")
            scenarios.append(dict(n=n, discordance=a, stale_given_discordance=b, positive_detection=float(p)))
    minimum = {str(m): next((i for i in range(m+1) if 2*i > m and exact(m, i) <= Fraction(1, 20)), None)
               for m in range(65)}
    return dict(model_calls=0, scenarios=scenarios, minimum_stale_only_given_discordance=minimum,
                assumption="Hypothetical iid scene pairs. Shared histories violate this simplification. "
                           "No actual power guarantee and no extension or stopping rule.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    save(parser.parse_args().output, sensitivity())
