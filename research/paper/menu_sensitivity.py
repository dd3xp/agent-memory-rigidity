"""Offline sensitivity of a two-sided sign test under specified block probabilities."""

from fractions import Fraction
from math import comb
from pathlib import Path

OUTPUT = (Path(__file__).resolve().parents[1] / "benchmark-results" /
          "identification-controls" / "menu-switches" / "sensitivity.csv")


def sign_p(n, positive):
    """Exact two-sided fair sign probability after dropping tied blocks."""
    if not 0 <= positive <= n:
        raise ValueError("Invalid sign counts")
    tail = sum(comb(n, i) for i in range(min(positive, n - positive) + 1))
    return min(Fraction(1), Fraction(2 * tail, 2 ** n))


def _mass(n, hits, p):
    return comb(n, hits) * p ** hits * (1 - p) ** (n - hits)


def sensitivity(blocks, informative, positive):
    """Independent identical blocks. Ties are random. No empirical rates are used."""
    q, p = Fraction(informative), Fraction(positive)
    if not 0 <= q <= 1 or not 0 <= p <= 1 or blocks < 1:
        raise ValueError("Invalid design parameters")
    return sum(_mass(blocks, n, q) * _mass(n, k, p)
               for n in range(blocks + 1) for k in range(n + 1)
               if sign_p(n, k) <= Fraction(1, 20))


def table():
    rows = ["blocks,prob_nonzero,prob_positive_given_nonzero,two_sided_rejection_probability"]
    for blocks in (6, 12):
        for q in ("1/4", "1/2", "1"):
            for p in ("1/2", "3/4", "9/10", "1"):
                chance = sensitivity(blocks, q, p)
                rows.append(f"{blocks},{q},{p},{float(chance):.8f}")
    return "\n".join(rows) + "\n"


if __name__ == "__main__":
    if OUTPUT.read_text(encoding="utf-8") != table():
        raise SystemExit("Design table differs")
    print("Verified hypothetical sign-test sensitivity. No empirical outcomes.")
