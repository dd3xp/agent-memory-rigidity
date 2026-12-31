"""Offline presentation template for the proposed v77 calibration.

No seed is reserved here. Nothing in this file allocates tasks or calls a model.
The cost labels are used only for counterbalancing, outside the request body.
"""
from collections import Counter
from itertools import permutations, product
from random import Random

from research.check_feasibility77 import check
from research.feasibility77_replay import feasible

CELLS = tuple(product((0, 1), ("keep", "switch"), ("facts", "self")))
STEPS = (0, 1, 7, 2, 6, 3, 5, 4)


def verify(orders):
    """Check each independent block, including both orientations of each paired job."""
    check(len(orders) == 64, "one presentation order per history")
    for start in range(0, 64, 8):
        block = orders[start:start + 8]
        check(all(Counter(row) == Counter(CELLS) for row in block), "cells")
        check(all(Counter(col) == Counter(CELLS) for col in zip(*block, strict=True)), "positions")
        edges = Counter(pair for row in block for pair in zip(row, row[1:]))
        check(edges == Counter(permutations(CELLS, 2)), "preceding cell")
        for clock, target in product((0, 1), ("keep", "switch")):
            facts, own = ((clock, target, arm) for arm in ("facts", "self"))
            check(sum(row.index(facts) < row.index(own) for row in block) == 4, "arm first")


def template(domain, seed):
    check(domain in {"route", "schedule"} and isinstance(seed, str) and seed, "template input")
    rng = Random(f"v77/presentation/{domain}/{seed}")
    orders = []
    for _ in range(8):
        cells = rng.sample(CELLS, 8)
        for offset in rng.sample(range(8), 8):
            orders.append(tuple(cells[(offset + x) % 8] for x in STEPS))
    verify(orders)
    return tuple(orders)


def indices(domain, family, order):
    """Resolve order to task indices, regardless of which tariff was shuffled first."""
    check(Counter(order) == Counter(CELLS), "bad history order")
    assignment = {}
    for clock, row in enumerate(family["tests"]):
        for price, job in enumerate(row):
            fees = sorted(feasible(domain, job).values())
            check(fees in ([88, 100], [100, 112]), "invalid job")
            target = "switch" if fees[0] == 88 else "keep"
            check((clock, target) not in assignment, "repeated target")
            assignment[clock, target] = price
    check(set(assignment) == {cell[:2] for cell in CELLS}, "incomplete targets")
    check(assignment[0, "keep"] != assignment[1, "keep"], "absent crossover")
    return tuple((clock, assignment[clock, target], arm) for clock, target, arm in order)
