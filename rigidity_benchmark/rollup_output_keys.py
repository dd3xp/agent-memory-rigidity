"""Offline control for stream identity versus the tool key on two-solution orders.

Permutations map numeric role indices to indices in the original alphabet of
one history. The two old selected triples are disjoint. All eight boards keep
the same two admissible raw tool vectors. There is no live request interface.
"""
from functools import lru_cache
from itertools import permutations, product
from typing import NamedTuple

from . import openness47_design as h
from .price44_request import execute_plan
from .rollup43_design import NAMES, display
from .rollup_geometry import PLANS


IDENTITY = tuple(range(7))
A = tuple(i for i in IDENTITY if h.A[i] == "1")
B = tuple(i for i in IDENTITY if h.B[i] == "1")
SPARE = tuple(i for i in IDENTITY if i not in A + B)
CELLS = tuple(product((False, True), repeat=3))


class Layout(NamedTuple):
    alternate_names: tuple
    keys: tuple
    alternate_keys: tuple

    def valid(self):
        exact = all(isinstance(p, tuple) and all(type(i) is int for i in p) for p in self)
        return exact and self in layouts()


def _relative(source, target):
    """Map a source letter index to the target letter on that same row."""
    return tuple(target[source.index(i)] for i in IDENTITY)


def _shape(order):
    remaining = set(IDENTITY)
    lengths = []
    while remaining:
        start = min(remaining)
        i, size = start, 0
        while i in remaining:
            remaining.remove(i)
            size += 1
            i = order[i]
        lengths.append(size)
    return tuple(sorted(lengths))


def _assignments(first, second):
    for left, right in product(permutations(first), permutations(second)):
        mapping = dict(zip(A + B + SPARE, left + right, strict=True))
        yield tuple(mapping[i] for i in IDENTITY)


@lru_cache(maxsize=1)
def layouts():
    """Enumerate balanced rectangles without notes, answers or performance filters."""
    # Names send A to B, B to A, and leave the spare alone.
    swaps = [s for s in _assignments(B, A + SPARE) if s[SPARE[0]] == SPARE[0]
             and _shape(s) == (1, 2, 4)]
    # When both cues agree, old selected letters still map to old selected keys.
    same = [d for d in _assignments(A, B + SPARE) if _shape(d) == (3, 4)]
    result = []
    for swap, base, aligned in product(swaps, same, same):
        alt = tuple(aligned[i] for i in swap)
        if (_shape(alt) == _shape(_relative(swap, base)) == (3, 4)
                and _shape(_relative(base, alt)) == (1, 2, 4)
                and base[SPARE[0]] == alt[SPARE[0]]):
            result.append(Layout(swap, base, alt))
    return tuple(result)


def board(group, layout, cell):
    """Each independent intervention changes just one column of each order."""
    if not isinstance(layout, Layout) or not layout.valid():
        raise ValueError("Expected a balanced layout")
    if not isinstance(cell, tuple) or len(cell) != 3 or any(type(x) is not bool for x in cell):
        raise ValueError("Expected three binary switches")
    changed, swap_name, swap_key = cell
    names = group["names"]
    if sorted(names) != list(NAMES) or sorted(group["view"]) != list(NAMES):
        raise ValueError("Unexpected roster")
    order = h.task(group, item=dict(width=2, changed=changed))
    streams = layout.alternate_names if swap_name else IDENTITY
    keys = layout.alternate_keys if swap_key else layout.keys
    for row in order["streams"]:
        i = names.index(row["stream"])
        row.update(stream=names[streams[i]], publish_key=names[keys[i]])
    return order


def translate(order, bits, *, to_keys):
    """Convert a complete plan between column alphabets, including rejected plans."""
    if bits not in PLANS or type(to_keys) is not bool:
        raise ValueError("Expected a seven-action vector and an explicit direction")
    rows = order["streams"]
    for column in ("stream", "publish_key"):
        if sorted(r[column] for r in rows) != list(NAMES):
            raise ValueError("Each column must give every letter exactly once")
    source, target = ("stream", "publish_key") if to_keys else ("publish_key", "stream")
    values = {r[target]: bits[NAMES.index(r[source])] for r in rows}
    return "".join(values[n] for n in NAMES)


def evaluate(order, keys):
    """Decode the actual key vector, then charge all seven actions even on rejection."""
    plan = translate(order, keys, to_keys=False)
    return execute_plan(order, plan, "submitted")


def examples(group, layout):
    """Synthetic policies only. The optimizer supplies one explicit control."""
    prior = display(h.A, group["names"])
    for cell in CELLS:
        order = board(group, layout, cell)
        legal = h.feasible(order)
        if sorted(legal.values()) != [22, 34]:
            raise ValueError("Expected the matched two-solution tariff")
        cheap = min(legal, key=legal.get)
        # A vector chosen by stream must be translated before calling the tool.
        actions = dict(
            name=translate(order, prior, to_keys=True),
            key=prior,
            cheap=translate(order, cheap, to_keys=True),
            cheap_without_translation=cheap,
        )
        for policy, raw in actions.items():
            outcome = evaluate(order, raw)
            yield cell, policy, raw, outcome
