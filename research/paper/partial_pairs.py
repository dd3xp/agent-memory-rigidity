"""Identification sets for a paired binary outcome with unobserved assignments.

This is a post-registration diagnostic. Never convert a hypothetical completion
to a recorded response or use its tail probability as a test on a stopped batch.
"""
from collections import Counter
from fractions import Fraction
from itertools import product
from math import comb


LABELS = ("old", "other", "unobserved")
POSSIBLE = {"old": (True,), "other": (False,), "unobserved": (True, False)}


def tabulate(pairs):
    """The first entry always refers to the workflow. A recorded rejection is other."""
    counts = Counter(tuple(pair) for pair in pairs)
    if counts.keys() - set(product(LABELS, repeat=2)):
        raise ValueError("Unrecognized outcome")
    return {a: {b: counts[a, b] for b in LABELS} for a in LABELS}


def discordances(grid):
    """All achievable (workflow only, comparison only) counts, preserving partially observed pairs."""
    if set(grid) != set(LABELS) or any(set(row) != set(LABELS) for row in grid.values()):
        raise ValueError("Expected both margins over three labels")
    frontier = {(0, 0)}
    for left, right in product(LABELS, repeat=2):
        n = grid[left][right]
        if type(n) is not int or n < 0:
            raise ValueError("Expected a nonnegative integer count")
        steps = {(int(x and not y), int(y and not x))
                 for x, y in product(POSSIBLE[left], POSSIBLE[right])}
        for _ in range(n):
            frontier = {(a+u, b+v) for a, b in frontier for u, v in steps}
    return frontier


def tail(plus, minus):
    """Inclusive absolute sign tail for a given completed 2x2 table."""
    n = plus+minus
    return Fraction(sum(comb(n, j) for j in range(n+1) if abs(n-2*j) >= abs(plus-minus)), 2**n)


def bounds(grid, planned):
    if type(planned) is not int or planned <= 0:
        raise ValueError("Expected a nonempty frozen denominator")
    points = discordances(grid)
    if sum(sum(row.values()) for row in grid.values()) != planned:
        raise ValueError("Partial grid omits planned pairs")
    incomplete = sum(grid["unobserved"].values())+sum(grid[x]["unobserved"] for x in LABELS[:2])
    differences = sorted({a-b for a, b in points})
    tails = sorted({tail(a, b) for a, b in points})
    return dict(planned=planned, complete=planned-incomplete, unobserved=incomplete+grid["unobserved"]["unobserved"],
                net_counts=differences, fraction_limits=[str(Fraction(x, planned))
                                                        for x in (differences[0], differences[-1])],
                possible_complete_table_tails=[str(tails[0]), str(tails[-1])],
                full_table_observed=incomplete == 0)
