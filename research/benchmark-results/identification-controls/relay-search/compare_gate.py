"""Check the exact control distributions with the original registered scoring rule."""

import json
import sys
from collections import Counter
from fractions import Fraction
from itertools import combinations_with_replacement, product
from math import prod
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3]))

from rigidity_benchmark.relay57_score import compare  # noqa: E402


def panel(signs):
    out = {}
    for (m, k), sign in zip(product((8, 16), (3, 5)), signs, strict=True):
        pair = {}
        for name, direction in (("procedure", 1), ("facts", -1)):
            # Both tie types have zero net contribution on every endpoint.
            old = int(sign == direction)
            pair[name] = dict(valid=1, old=old, paid_old=old, vs_cheaper=old)
        out[m, k, 20, True] = pair
    return out


def distribution(find, skip):
    law = Counter()
    for a, b in product((0, 1), repeat=2):
        # a and b indicate finding and applying an improvement in each arm.
        actual = find*(1-skip)
        law[b-a] += (actual if a else 1-actual)*(find if b else 1-find)
    return law


def check():
    data = json.loads((HERE / "exact.json").read_bytes())
    signs = list(product((-1, 0, 1), repeat=4))
    panels = list(map(panel, signs))
    laws, expected = [], []
    for unit, p in product(("label", "method"), ("0", "1/4")):
        row = data[unit][p]
        per_cell = [distribution(Fraction(q), Fraction(p)) for q in row["search_success"]]
        laws.append([prod(w[t] for w, t in zip(per_cell, v, strict=True)) for v in signs])
        expected.append({k: Fraction(x) for k, x in row["pass_probability"].items()})
    sums = [Counter() for _ in expected]
    total = 0
    for i, j, k in combinations_with_replacement(range(len(panels)), 3):
        axes = compare([panels[i], panels[j], panels[k]], True)["axes"]
        passed = {axis["axis"] for axis in axes if axis["forward"]}
        verdict = "both" if len(passed) == 2 else next(iter(passed))+"_only" if passed else "neither"
        multiplicity = {1: 1, 2: 3, 3: 6}[len({i, j, k})]
        for law, counts in zip(laws, sums, strict=True):
            counts[verdict] += multiplicity*law[i]*law[j]*law[k]
        total += multiplicity
    assert sums == expected and total == 3**12
    print(f"{total} ordered sign patterns agree across {len(sums)} exact distributions.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    check()
