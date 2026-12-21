"""Matched volume permutations for a broader-tolerance negative control.

The reference order supports enumeration only. Model-facing records need fresh
stream labels, presentation orders and independent old attempts.
"""
from argparse import ArgumentParser
from collections import defaultdict
from hashlib import sha256
from itertools import combinations, permutations, product
from pathlib import Path

from .nested_rollup import CENTER, describe, eligible, grid
from .rollup_geometry import PLANS, invert
from .runner import save


BASE = "1110000"
EDIT = "1111000"
TICKS = range(1, 5)
SUPPORT = {p: tuple(i for i, bit in enumerate(p) if bit == "1") for p in PLANS}


def supports(amounts, target):
    return [idx for idx in SUPPORT.values() if sum(amounts[i] for i in idx) == target]


def volumes(total):
    # Each volume is positive. The three unchanged active positions total 14,
    # the new position has volume 1 and the remaining three sum to 13.
    return [(a, b, total-a-b) for a in range(1, total-1) for b in range(1, total-a)]


def gaps(indices, column):
    errors = [abs(sum(column[i] for i in idx) - CENTER) for idx in indices]
    return tuple(sorted(x for x in errors if x <= 4))


def matches(amounts, left, right):
    # With fixed amount sums, only subsets that meet the exact target matter.
    old, new = supports(amounts, 20), supports(amounts, 22)
    if min(len(old), len(new)) < 4:
        return
    groups = defaultdict(lambda: [[], []])
    for x, y in product(left, right):
        v = x + (1,) + y
        stable = gaps(old, v)
        if stable not in ((0,), (0, 2, 3, 4)):
            continue
        rest = stable[1:]
        if gaps(new, v) == (1,) + rest:
            groups[tuple(sorted(x)), tuple(sorted(y))][bool(rest)].append(v)
    for flat, growing in groups.values():
        for curved, constant in product(growing, flat):
            yield dict(amounts=amounts, growing=curved, flat=constant)


def inventory():
    """Keep a single minimally rearranged pair per distinct amount multiset."""
    left, right = volumes(14), volumes(13)
    options = [i for i in range(1, 20) if i != 2]
    triples = list(combinations(options, 3))
    by_amount = defaultdict(list)
    for x in (s for s in triples if sum(s) == 20):
        for y in (s for s in triples if sum(s) == 31 and not set(x).intersection(s)):
            amounts = x + (2,) + y
            for pair in matches(amounts, left, right):
                by_amount[tuple(sorted(amounts))].append(pair)

    def rank(pair):
        return (sum(a != b for a, b in zip(pair["growing"], pair["flat"])),
                pair["amounts"], pair["growing"], pair["flat"])

    return sum(map(len, by_amount.values())), [min(by_amount[k], key=rank) for k in sorted(by_amount)]


def old_records():
    """Distinct old triples. A second amount-correct plan fails on volume."""
    choices = [i for i in range(1, 20) if i != 2]
    rest = [s for s in combinations(choices, 4) if sum(s) == 33]
    used = set()
    columns = [p+q for p, q in product(volumes(14), permutations((1, 2, 4, 7))) if len(set(p)) == 3]
    for x in combinations(choices, 3):
        if sum(x) != 20:
            continue
        for y in rest:
            a = x + y
            key = tuple(sorted(a))
            if len(set(a)) < 7 or key in used:
                continue
            potential = supports(a, 20)
            if len(potential) != 2:
                continue
            valid = (col for col in columns if gaps(potential, col) == (0,))
            v = min(valid, key=lambda col: sha256(bytes(a+col)).digest(), default=None)
            if v is not None:
                yield dict(amounts=a, volumes=v)
                used.add(key)
                break


def assign_old(training, pairs):
    """Avoid repeated active triples and same-identity prices across episodes."""
    blocks = [[] for _ in pairs]
    for half in (training[:len(pairs)], training[len(pairs):]):
        def overlap(assignment):
            return sum(len(set(rec["amounts"][:3]).intersection(prior["amounts"][:3]))
                       for i, rec in enumerate(assignment) for prior in [pairs[i]] + blocks[i])

        for i, item in enumerate(min(permutations(half), key=overlap)):
            references = [pairs[i]] + blocks[i]
            for x, y in product(permutations(range(3)), permutations(range(3, 7))):
                a = tuple(item["amounts"][j] for j in x+y)
                if all(all(u != v for u, v in zip(a, r["amounts"])) for r in references):
                    blocks[i].append(dict(amounts=a, volumes=tuple(item["volumes"][j] for j in x+y)))
                    break
            else:
                raise ValueError("Repeated price at the same identity")
    return blocks


def verify_history(row):
    values = grid(row["amounts"], row["volumes"])
    for goal, plan in ((20, BASE), (33, invert(BASE))):
        if values[plan] != (goal, CENTER) or eligible(values, goal, 4) != [plan]:
            raise ValueError("Old tasks must identify one initial solution")
        if len(supports(row["amounts"], goal)) != 2:
            raise ValueError("Old task no longer tests the volume requirement")


def verify_pair(pair):
    a, g, f = (pair[k] for k in ("amounts", "growing", "flat"))
    if (len(set(a)) != 7 or any(len(c) != 7 or min(c) <= 0 for c in (a, g, f))
            or sorted(g[:3]) != sorted(f[:3]) or sorted(g[4:]) != sorted(f[4:])
            or g[3] != 1 or f[3] != 1 or a[3] != 2):
        raise ValueError("Invalid amount or unmatched volume multiset")
    tables = {name: grid(a, pair[name]) for name in ("growing", "flat")}
    cells = []
    for mirror in (False, True):
        origin = invert(BASE) if mirror else BASE
        fixed = invert(EDIT) if mirror else EDIT
        stable, changed = (33, 31) if mirror else (20, 22)
        for name, values in tables.items():
            if (values[origin] != (stable, CENTER)
                    or values[fixed] != (changed, CENTER + (-1 if mirror else 1))):
                raise ValueError("Matched history and correction totals changed")
            for goal in (stable, changed):
                target = fixed if goal == changed else origin
                previous = set()
                for t in TICKS:
                    winners = eligible(values, goal, t)
                    facts = describe(winners, origin)
                    if (len(winners) != (t if name == "growing" else 1)
                            or not previous.issubset(winners) or target not in winners
                            or facts["distance"] != int(goal == changed)
                            or facts["one_edit"] != ([fixed] if goal == changed else [])):
                        raise ValueError("Wrong count, nesting or nearest repair")
                    previous = set(winners)
                    cells.append(dict(ledger=name, mirrored=mirror, amount=goal, tolerance=t,
                                      solutions=winners, previous=origin, closest=target))
    return cells


def control():
    count, pairs = inventory()
    training = list(old_records())
    if len(pairs) != 6 or len(training) != 2*len(pairs):
        raise ValueError("Changed matched-pair inventory")
    records = training + pairs
    if len({tuple(sorted(r["amounts"])) for r in records}) != len(records):
        raise ValueError("Repeated amount multiset")
    blocks = []
    for i, (row, old) in enumerate(zip(pairs, assign_old(training, pairs))):
        for rec in old:
            verify_history(rec)
        if len({tuple(sorted(r["amounts"][:3])) for r in [row] + old}) != 3:
            raise ValueError("Repeated active triple")
        blocks.append(dict(number=i+1, ledgers=row, cells=verify_pair(row), old=old))
    return dict(type="environment_only", model_calls=0, plans=len(PLANS), candidate_pairs=count,
                blocks=blocks, plan_evaluations=len(PLANS)*(len(training)+2*len(pairs)),
                heldout_checks=sum(len(b["cells"]) for b in blocks)*len(PLANS))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    save(parser.parse_args().output, control())
