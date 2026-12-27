"""Exact design check for v48 using polynomial support and synthetic decisions.

No imports from the scoring or execution code. The order of a count vector is
(left base, left twin, right base, right twin); each count is in 0..2.
"""
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import product
from math import comb, prod


def project(hits):
    """Return the magnitude class and observed product for one block-width pair."""
    if len(hits) != 4 or any(type(x) is not int or x not in (0, 1, 2) for x in hits):
        raise ValueError("Expected one complete set of four repeat counts")
    a, b, c, d = hits
    m, n = a+c, b+d
    # At a job with m successes, at most min(m,4-m) can separate the notes.
    return min(m, 4-m)*min(n, 4-n), (a-c)*(b-d)


@lru_cache(maxsize=None)
def polynomial(ones, twos, fours):
    """Coefficients indexed from -M to M. Shifted factors have constant term one."""
    if min(ones, twos, fours) < 0 or ones+twos+fours > 20:
        raise ValueError("Outside registered support")
    for step, central, count, prev in (
            (4, 16, fours, (ones, twos, fours-1)),
            (2, 4, twos, (ones, twos-1, fours)),
            (1, 0, ones, (ones-1, twos, fours))):
        if count:
            previous = polynomial(*prev)
            out = [0]*(len(previous)+2*step)
            for i, v in enumerate(previous):
                out[i] += v
                out[i+step] += central*v
                out[i+2*step] += v
            return tuple(out)
    return (1,)


@lru_cache(maxsize=None)
def critical(ones, twos, fours):
    """Smallest attainable positive statistic meeting the frozen tail criterion."""
    coefs = polynomial(ones, twos, fours)
    denominator = (2**ones)*(6**twos)*(18**fours)
    if sum(coefs) != denominator or coefs != coefs[::-1]:
        raise ValueError("Wrong polynomial mass")
    radius = len(coefs)//2
    boundary, tail = None, 0
    for t in range(radius, 0, -1):
        weight = coefs[t+radius]
        if weight:
            tail += weight
            if 20*tail > denominator:
                break
            boundary = t
    return boundary


def independent_check(rows):
    """Recompute the registered tail using only four counts per eligible task pair."""
    if not rows:
        return None
    if len(rows) > 20:
        raise ValueError("Outside design")
    pairs = [project(r) for r in rows]
    histogram = Counter(scale for scale, _ in pairs)
    counts = tuple(histogram[i] for i in (1, 2, 4))
    stat = sum(value for _, value in pairs)
    coefficients = polynomial(*counts)
    radius = len(coefficients)//2
    tail = sum(coefficients[stat+radius:])
    denominator = sum(coefficients)
    factor, remainder = divmod(36**len(rows), denominator)
    threshold = critical(*counts)
    signal = threshold is not None and stat >= threshold
    if remainder or signal != (stat > 0 and 20*tail <= denominator):
        raise ValueError("Invalid tail")
    return dict(pairs=len(rows), degenerate=histogram[0], scale_counts=list(counts),
                max_statistic=radius, minimum_tail_denominator=denominator,
                critical_statistic=threshold, statistic=stat, numerator=tail*factor,
                denominator=36**len(rows), p=tail/denominator, signal=signal)


def kernel(tenths):
    """Joint law of class and product from eight independent Bernoulli choices."""
    if len(tenths) != 4 or any(type(x) is not int or not 0 <= x <= 10 for x in tenths):
        raise ValueError("Use probabilities in tenths")
    law = Counter()
    for hits in product(range(3), repeat=4):
        weight = prod(comb(2, k)*p**k*(10-p)**(2-k) for p, k in zip(tenths, hits, strict=True))
        if weight:
            law[project(hits)] += weight
    a, b, c, d = tenths
    if (sum(law.values()) != 10**8
            or sum(t*w for (_, t), w in law.items()) != 4*(a-c)*(b-d)*10**6):
        raise ValueError("Invalid product distribution")
    return law


def advance(states, law):
    out = defaultdict(int)
    for (magnitude, delta), weight in law.items():
        i, j, k = (int(magnitude == n) for n in (1, 2, 4))
        for (a, b, c, t), mass in states.items():
            out[a+i, b+j, c+k, t+delta] += weight*mass
    return out


def summarize_states(states, blocks):
    """Under the stated synthetic alternative. Integer numerators, shared denominator."""
    denominator = 10**(16*blocks)
    mass = favorable = testable = 0
    for (a, b, c, t), weight in states.items():
        mass += weight
        threshold = critical(a, b, c)
        if threshold is not None:
            testable += weight
            if t >= threshold:
                favorable += weight
    if mass != denominator or not 0 <= favorable <= testable <= denominator:
        raise ValueError("Incomplete scenario")
    return dict(blocks=blocks, denominator=denominator, attainable=testable,
                detected=favorable, attainable_rate=testable/denominator,
                detection_rate=favorable/denominator)


def sensitivity(narrow, wide, sizes=(2, 5, 10)):
    if not sizes or any(type(n) is not int or not 1 <= n <= 10 for n in sizes):
        raise ValueError("Use 1 to 10 admitted distinct-note blocks")
    first, second = kernel(narrow), kernel(wide)
    states = {(0, 0, 0, 0): 1}
    result = []
    for blocks in range(1, max(sizes)+1):
        states = advance(advance(states, first), second)
        if blocks in sizes:
            result.append(summarize_states(states, blocks))
    return result


def study():
    """Synthetic only. Values refer to unconditional old submissions under repricing."""
    common = (3, 3, 3, 3)
    recurring = (5, 5, 1, 1)
    settings = dict(sparse=(1, 1, 1, 1), common=common, task_only=(5, 1, 5, 1),
                    weak_note=(4, 4, 2, 2), recurring_note=recurring, strong_note=(6, 6, 0, 0),
                    crossover=(5, 1, 1, 5), one_twin=(5, 3, 1, 3))
    grid = {label: (p, p) for label, p in settings.items()}
    grid["wide_only"] = (common, recurring)
    results = {}
    for label, (p, q) in grid.items():
        results[label] = dict(width8_tenths=list(p), width16_tenths=list(q),
                              exact=sensitivity(p, q))
    return dict(synthetic_only=True, live_decisions_used=0, new_model_calls=0,
                pair_order=["left_base", "left_twin", "right_base", "right_twin"],
                scenarios=results)


if __name__ == "__main__":
    import json
    print(json.dumps(study(), sort_keys=True, indent=2))
