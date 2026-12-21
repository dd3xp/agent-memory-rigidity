"""Sensitivity to an assignment-dependent decision to submit a product.

Unseen directions are a mathematical device. They never replace the observed
scores or count as additional deliveries or attempted actions.
"""
from argparse import ArgumentParser
from collections import Counter
from functools import lru_cache
from itertools import product
from math import comb
from pathlib import Path

from research.build_reuse import digest
from .competing_score import randomization
from .runner import load, save


def direction(target, value):
    """Use West-only as +1 and East-only as -1 in both studies."""
    if type(target) is not int or target not in range(4):
        raise ValueError("Unrecognized target")
    if value is None:
        return None
    if type(value) is not int or value not in range(4):
        raise ValueError("Unrecognized submitted product")
    return {1: 1, 2: -1}.get(target ^ value, 0)


def _choices(value):
    if value is None:
        return (-1, 0, 1)
    if type(value) is not int or value not in (-1, 0, 1):
        raise ValueError("Unrecognized direction")
    return (value,)


@lru_cache(maxsize=1024)
def _distribution(ones, twos):
    """Unsigned weights 1 and 2, aggregated via independent binomial counts."""
    totals = Counter()
    for j, k in product(range(ones+1), range(twos+1)):
        s = 2*j - ones + 4*k - 2*twos
        totals[abs(s)] += comb(ones, j)*comb(twos, k)
    return totals


def _tails(n, state):
    net, ones, twos = state
    raw = _distribution(ones, twos)
    return sum(c for s, c in raw.items() if s >= abs(net)) << (n-ones-twos)


def _complete(pairs):
    """Keep one attainable witness per sufficient state, including all ties."""
    states = {(0, 0, 0): ()}
    for left, right in pairs:
        increments = {}
        for a, b in product(_choices(left), _choices(right)):
            increments.setdefault(a-b, (a, b))
        next_states = {}
        for (net, ones, twos), path in states.items():
            for d, witness in increments.items():
                key = net+d, ones+int(abs(d) == 1), twos+int(abs(d) == 2)
                next_states.setdefault(key, path+(witness,))
        states = next_states
    return states


def sensitivity(pairs, reference):
    """Maximize the exact swap p over all completions without dropping any pair."""
    if not pairs:
        if reference is not None:
            raise ValueError("No registered analysis is possible")
        return None
    n = len(pairs)
    states = _complete(pairs)
    observed = [(a or 0) - (b or 0) for a, b in pairs]
    checked = randomization(iter(observed))
    if checked != reference:
        raise ValueError("Mismatched observed score, swap distribution or test")
    m = sum(a is None for p in pairs for a in p)
    lo, hi = min(states), max(states)
    if (lo[0], hi[0]) != (sum(observed)-m, sum(observed)+m):
        raise ValueError("Invalid support bounds")
    worst = max(states, key=lambda s: (_tails(n, s), -abs(s[0])))
    tail = _tails(n, worst)
    if tail < checked["extreme"]:
        raise ValueError("Observed zero fill missing from feasible states")
    witness = []
    for i, (original, pair) in enumerate(zip(pairs, states[worst], strict=True)):
        for j, value in enumerate(original):
            if value is None:
                witness.append(dict(row=i, position=j, hypothetical_direction=pair[j]))
            elif value != pair[j]:
                raise ValueError("A known direction was overwritten")
    crosscheck = randomization(a-b for a, b in states[worst])
    if tail != crosscheck["extreme"] or worst[0] != crosscheck["net"]:
        raise ValueError("Witness fails the independent swap count")
    k = sum(v != 0 for v in observed)
    return dict(observed=checked, missing=m, missing_scenes=sum(None in p for p in pairs),
                nonzero_scenes=k, smallest_p_at_observed_magnitudes=min(1, 2/(1 << k)),
                direction_completions=3**m, sufficient_states=len(states), net_bounds=[lo[0], hi[0]],
                rate_bounds=[lo[0]/(2*n), hi[0]/(2*n)], max_extreme=tail,
                max_two_sided_p=tail/(1 << n), witness=witness,
                robust_forward=lo[0] > 0 and 20*tail <= 1 << n,
                robust_reverse=hi[0] < 0 and 20*tail <= 1 << n)


def study(folder, version):
    """Align the two role conventions. Keep independent rosters and tests."""
    file = folder/"analysis/scores.json"
    s = load(file)
    pairs, labels, seen = [], [], set()
    if version == 28:
        records = [(r["target"], r["west"], r["east"], r["delta"]) for r in s["scenes"]]
        key = "absolute"
    elif version == 40:
        records = [(r["target"], r["outcomes"]["A"], r["outcomes"]["B"], r["change"]["score"])
                   for r in s["cells"]]
        key = "submitted"
    else:
        raise ValueError("Unregistered role convention")
    for target, a, b, wanted in records:
        ids = [a["slot"], b["slot"]]
        if set(ids) & seen or len(set(ids)) != 2:
            raise ValueError("Duplicate position")
        seen.update(ids)
        if version == 28 and (a["source"], b["source"]) != (target ^ 1, target ^ 2):
            raise ValueError("Assignment orientation changed")
        if any(r["delivered"] != (r[key] == target) for r in (a, b)):
            raise ValueError("Inconsistent outcome")
        x, y = direction(target, a[key]), direction(target, b[key])
        if (x or 0) - (y or 0) != wanted:
            raise ValueError("Per-scene direction changed")
        pairs.append((x, y))
        labels.append(dict(slots=ids, directions=[x, y], target=target))
    return dict(version=version, input_sha256=digest(file.read_bytes()), records=labels,
                diagnostic=sensitivity(pairs, s["registered"]))


def analyze(root):
    return dict(post_hoc=True, model_calls=0, imputation_for_original_score=False,
                v28=study(root/"release-v28-competing", 28),
                v40=study(root/"release-v40-symmetric-repair", 40))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("releases", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, analyze(args.releases))
