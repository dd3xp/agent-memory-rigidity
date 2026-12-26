"""Standalone v10 numerical check. No external files, package imports or network."""

from collections import Counter
from fractions import Fraction
from math import comb
from typing import NamedTuple

# Assigned opportunities, eligible pairs, histories with at least one pair,
# and pooled (eligible pairs per history, positive pairs, negative pairs).
# Omit strata without discordance. Count ties when determining history sizes and eligibility.
CHANGED = (64, 28, 16, ((2, 1, 0),))
STABLE = (64, 0, 0, ())


class Estimate(NamedTuple):
    net: int
    by_history: Fraction
    by_pair: Fraction
    extreme: int
    assignments: int


def calculate(assigned, pairs, histories, bins):
    """A positive pair repeats the obsolete first operation only with the procedure."""
    if (any(type(x) is not int for x in (assigned, pairs, histories))
            or not 0 <= histories <= pairs <= 4 * histories <= assigned == 64):
        raise ValueError("Infeasible counts for the four opportunities per history")
    # Every discordant pair in a history of size k has integer weight 12/k.
    # Check if some population of residual histories can supply the remaining ties.
    h, n = histories, pairs
    sizes = set()
    net = score = 0
    mass = Counter({0: 1})
    for k, plus, minus in bins:
        if (any(type(x) is not int for x in (k, plus, minus))
                or k not in (1, 2, 3, 4) or k in sizes or min(plus, minus) < 0
                or not 1 <= plus + minus <= pairs):
            raise ValueError("Expected one occupied row per discordant weight")
        sizes.add(k)
        m = plus + minus
        required = (m + k - 1) // k
        h -= required
        n -= required * k
        if not 0 <= h <= n <= 4 * h:
            raise ValueError("Insufficient histories or pairs for these multiplicities")
        w = 12 // k
        net += plus - minus
        score += w * (plus - minus)
        # Conditional on the gates, signs flip independently by pair.
        updated = Counter()
        for j in range(m + 1):
            change, ways = (2 * j - m) * w, comb(m, j)
            for total, count in mass.items():
                updated[total + change] += count * ways
        mass = updated
    if not histories:
        return None
    extreme = sum(count for s, count in mass.items() if abs(s) >= abs(score))
    return Estimate(net, Fraction(score, 12 * histories), Fraction(net, pairs),
                    extreme, sum(mass.values()))


def main():
    result = calculate(*CHANGED)
    if result is None or calculate(*STABLE) is not None:
        raise ValueError("Unexpected eligibility in the frozen worlds")
    assigned, n, h, bins = CHANGED
    ties = n - sum(pos + neg for _, pos, neg in bins)
    print("Stable eligible", STABLE[1], "of", STABLE[0], "estimate undefined")
    print("Changed eligible", n, "of", assigned, "histories", h, "tied pairs", ties)
    print("Pair average", result.by_pair, "extreme", result.extreme, "of", result.assignments)
    print("version status units positions net estimate two_sided")
    print(10, "registered", n, n, result.net, result.by_history,
          Fraction(result.extreme, result.assignments))


if __name__ == "__main__":
    main()
