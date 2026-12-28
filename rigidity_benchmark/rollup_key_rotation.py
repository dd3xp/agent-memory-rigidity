"""Unregistered, offline candidate. Reverse which vector a translation slip favors."""

from collections import Counter
from copy import deepcopy
from functools import lru_cache
from itertools import combinations
from typing import NamedTuple

from .openness47_design import feasible
from .rollup_key_ambiguity import synthetic_choice
from .rollup_output_keys import (A, B, CELLS, IDENTITY, Layout, _relative, _shape,
                                 board, evaluate, layouts)
from .schedule_offers import require


class Shift(NamedTuple):
    base: Layout
    rename: tuple


def _selected(permutation, rows):
    return frozenset(permutation[i] for i in rows)


def _cycles():
    for triple in combinations(IDENTITY, 3):
        for step in (1, 2):
            move = list(IDENTITY)
            for j, i in enumerate(triple):
                move[i] = triple[(j+step) % 3]
            yield tuple(move)


def _match(layout, move):
    # Dislodge the old triple. Move the other stream triple onto the
    # alternative legal key vector using exactly the same cycle in both cells.
    targets = {_selected(layout.keys, x) for x in (A, B)}
    other, = targets-{frozenset(A)}
    for offset, initial in enumerate((IDENTITY, layout.alternate_names)):
        new = tuple(move[i] for i in initial)
        agree, opposite = (A, B) if not offset else (B, A)
        if _selected(new, opposite) != other or _selected(new, agree) in targets:
            return False
        if any(_shape(_relative(new, keys)) != (3, 4)
               for keys in (layout.keys, layout.alternate_keys)):
            return False
    return True


@lru_cache(maxsize=1)
def candidates():
    """One common three-cycle per eligible layout, without any performance filter."""
    pairs = tuple(Shift(layout, move) for layout in layouts() for move in _cycles()
                  if _match(layout, move))
    require(len({p.base for p in pairs}) == len(pairs) == 72)
    return pairs


def probe(group, shift, cell):
    """Two current jobs sharing amounts, prices, required outputs and key columns."""
    require(shift in candidates())
    first = board(group, shift.base, cell)
    second = deepcopy(first)
    names = group["names"]
    mapping = {names[i]: names[j] for i, j in enumerate(shift.rename)}
    for row in second["streams"]:
        row["stream"] = mapping[row["stream"]]
    return first, second


def preview(group, shift):
    """Aggregate fictitious strategies on the same eight pairs. No calls or historical text."""
    totals = {"base": Counter(), "renamed": Counter()}
    prior = synthetic_choice(board(group, shift.base, (False, False, False)), repair_only=False)
    for cell in CELLS:
        jobs = probe(group, shift, cell)
        truth = [synthetic_choice(job, repair_only=False) for job in jobs]
        require(truth[0] == truth[1])
        for label, job in zip(totals, jobs, strict=True):
            require(sorted(feasible(job).values()) == [22, 34])
            for policy, vector in (("old", prior), ("repair", synthetic_choice(job, repair_only=True))):
                action = evaluate(job, vector)
                require(action["delivered"])
                if action["cost"] > 22:
                    totals[label][policy+("_old_expensive" if vector == prior else "_other_expensive")] += 1
    return {k: dict(v) for k, v in totals.items()}
