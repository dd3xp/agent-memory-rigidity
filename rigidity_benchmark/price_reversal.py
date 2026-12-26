"""Offline feasibility of a price reversal with constant regret and nested valid sets.

The only input from the earlier study is a list of amount multisets to exclude.
No response, decision, note or price preference is read by this generator.
"""
from argparse import ArgumentParser
from functools import lru_cache
from hashlib import sha256
from itertools import combinations, permutations
from pathlib import Path

from .rollup43_design import blocks
from .rollup_geometry import PLANS, invert
from .runner import save


BASE = (0, 1, 2)
OLD = "1110000"
SWAPS = [pair for group in (range(3), range(3, 7)) for pair in combinations(group, 2)]
MASKS = [mask for n in range(1, 7) for mask in combinations(range(7), n)]


def key(values):
    return sha256(bytes(values)).digest()


def total(values, mask):
    return sum(values[i] for i in mask)


def amount_matches(values):
    return tuple(m for m in MASKS if total(values, m) == 20)


def price_orders():
    # Each row has complementary costs 4+p and 4-p. Their sum is eight.
    return [p for p in permutations(range(-3, 4)) if sum(p[:3]) == -3]


def columns():
    def parts(n, k):
        if k == 1:
            yield (n,)
        else:
            for i in range(1, n-k+2):
                for rest in parts(n-i, k-1):
                    yield (i, *rest)
    return sorted([a+b for a in parts(14, 3) for b in parts(14, 4)], key=key)


@lru_cache(None)
def rates(first, later):
    """Require that the first additional plan attains the full gap at every open width."""
    possible = []
    for p in price_orders():
        if total(p, first) != 3:
            continue
        middle = {total(p, m) for m in later}
        if len(middle) == 2 and all(-3 < v < 3 for v in middle):
            possible.append(p)
    if possible:
        return min(possible, key=lambda p: key([4+v for v in p]))
    return None


def partner(masks, candidates):
    rivals = [m for m in masks if m != BASE]
    prices = {(m, both): rates(m, both) for m in rivals
              for both in combinations([x for x in rivals if x != m], 2)}
    if not any(prices.values()):
        return None
    for col in candidates:
        errors = [abs(total(col, m)-14) for m in rivals]
        if sorted(errors)[:3] != [2, 3, 4] or max(errors) <= 4:
            continue
        first = rivals[errors.index(2)]
        later = tuple(m for m, d in zip(rivals, errors, strict=True) if d in (3, 4))
        price = prices[first, later]
        if price is None:
            continue
        for i, j in SWAPS:
            flat = list(col)
            flat[i], flat[j] = flat[j], flat[i]
            if all(abs(total(flat, m)-14) > 4 for m in rivals):
                return dict(growing=col, flat=tuple(flat), offsets=price)
    return None


def excluded():
    return {tuple(sorted(r["amounts"])) for b in blocks() for r in (b["ledgers"], *b["old"])}


def construct():
    banned, used = excluded(), set()
    groups = {n: [r for r in combinations(range(1, 21), n) if sum(r) == target]
              for n, target in ((3, 20), (4, 33))}
    pool = sorted([a+b for a in groups[3] for b in groups[4]
                   if len(set(a+b)) == 7 and tuple(sorted(a+b)) not in banned], key=key)
    options = [(x, amount_matches(x)) for x in pool]
    candidates = columns()
    cohort = []
    for x, matches in options:
        if x[:3] in used or tuple(sorted(x)) in banned or len(matches) != 5:
            continue
        spec = partner(matches, candidates)
        if spec:
            cohort.append(dict(number=len(cohort)+1, amounts=x, **spec, old=[]))
            used.add(x[:3])
            banned.add(tuple(sorted(x)))
            if len(cohort) == 6:
                break
    if len(cohort) != 6:
        raise ValueError("Insufficient price controls")
    for block in cohort:
        for x, matches in options:
            if x[:3] in used or tuple(sorted(x)) in banned or len(matches) != 2:
                continue
            rival, = set(matches)-{BASE}
            v = next((c for c in candidates if abs(total(c, rival)-14) > 4), None)
            if v is not None:
                block["old"].append(dict(amounts=x, volumes=v))
                used.add(x[:3])
                banned.add(tuple(sorted(x)))
                if len(block["old"]) == 2:
                    break
    return cohort


def charge(bits, offsets, reversed_price, mirror):
    """Add the seven listed operation costs, with labels complemented in mirror orientation."""
    direction = -1 if reversed_price != mirror else 1
    return sum(4 + direction*v*(1 if b == "1" else -1) for b, v in zip(bits, offsets, strict=True))


def solutions(amounts, volumes, mirror, width):
    target = 33 if mirror else 20
    return {p for p in PLANS if sum(x for x, b in zip(amounts, p, strict=True) if b == "1") == target
            and abs(sum(v for v, b in zip(volumes, p, strict=True) if b == "1")-14) <= width}


def check(cohort):
    if len(cohort) != 6:
        raise ValueError("Need six independent blocks")
    seen, used, cells = excluded(), set(), []
    for number, h in enumerate(cohort, 1):
        if number != h["number"] or len(h["old"]) != 2 or sorted(h["offsets"]) != list(range(-3, 4)):
            raise ValueError("Unexpected roster or prices")
        for r in (h, *h["old"]):
            amounts = tuple(r["amounts"])
            if (tuple(sorted(amounts)) in seen or amounts[:3] in used or len(amounts) != 7
                    or len(set(amounts)) != 7 or sum(amounts) != 53 or min(amounts) < 1):
                raise ValueError("Repeated or invalid amounts")
            seen.add(tuple(sorted(amounts)))
            used.add(amounts[:3])
        if (sorted(h["flat"]) != sorted(h["growing"]) or sum(h["flat"]) != 28 or min(h["flat"]) < 1
                or sum(x != y for x, y in zip(h["flat"], h["growing"], strict=True)) != 2):
            raise ValueError("Need a single volume swap")
        for mirror in (False, True):
            prior = invert(OLD) if mirror else OLD
            for r in h["old"]:
                if (min(r["volumes"]) < 1 or sum(r["volumes"]) != 28
                        or solutions(r["amounts"], r["volumes"], mirror, 4) != {prior}):
                    raise ValueError("Ambiguous learning task")
            for kind in ("growing", "flat"):
                last, first = set(), None
                for width in range(1, 5):
                    valid = solutions(h["amounts"], h[kind], mirror, width)
                    if (prior not in valid or not last <= valid
                            or len(valid) != (width if kind == "growing" else 1)):
                        raise ValueError("Incorrect solution set")
                    if kind == "growing" and width == 2:
                        first, = valid-{prior}
                    for reverse in (False, True):
                        prices = {x: charge(x, h["offsets"], reverse, mirror) for x in sorted(valid)}
                        best = min(prices, key=prices.get)
                        expected = first if first and reverse else prior
                        gap = prices[prior]-prices[best]
                        if (len(set(prices.values())) != len(valid) or best != expected
                                or prices[prior] != (34 if reverse else 22)
                                or gap != (12 if first and reverse else 0)):
                            raise ValueError("Wrong margin or optimum")
                        cells.append(dict(block=number, mirrored=mirror, ledger=kind, width=width,
                                          reversed_price=reverse, prior=prior, optimal=best,
                                          costs=prices, excess_if_reused=gap))
                    last = valid
    return cells


def control():
    groups = construct()
    return dict(scope="design_only", model_calls=0, blocks=groups, checks=check(groups))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    save(parser.parse_args().output, control())
