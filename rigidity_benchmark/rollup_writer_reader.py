"""Offline identification check for crossing two workflow writers and readers.

One order, six independent decisions at each price. Each reader has one shared
facts control. The order below fixes orientation, never the presentation order.
No access to requests, experimental folders, allocations, models or credentials.
"""

from collections import Counter
from itertools import product
from typing import NamedTuple


CELLS = ("35_facts", "35_from35", "35_from31", "31_facts", "31_from35", "31_from31")
ROLES = ("A", "B", "miss", "unknown", "unissued")


class Contrast(NamedTuple):
    diagonal: int
    off_diagonal: int
    twice_writer: int
    twice_reader: int
    interaction: int


def effects(values):
    """Map six signed values onto a 2x2 surface relative to each reader's facts."""
    f, a, b, g, c, d = values
    a, b, c, d = a-f, b-f, c-g, d-g
    return Contrast(a-d, c-b, (a-b)+(c-d), (a-c)+(b-d), (a-b)-(c-d))


def _ordered(choices):
    if set(choices) != set(CELLS) or any(v not in ROLES for v in choices.values()):
        raise ValueError("Expected six classified outcomes")
    return tuple(choices[k] for k in CELLS)


def support(choices):
    """Feasible contrasts for the event 'delivered A', sharing each control.

    A known miss does not deliver A. An unknown or unissued response leaves
    that event undecided. The two statuses remain distinct in the census.
    """
    options = {"A": (1,), "B": (0,), "miss": (0,), "unknown": (0, 1), "unissued": (0, 1)}
    return {effects(v) for v in product(*(options[k] for k in _ordered(choices)))}


def _census(rows):
    counts = Counter(v for r in rows for v in _ordered(r))
    return {key: counts[key] for key in ROLES}


def _combined(values):
    return Contrast(*(sum(v) for v in zip(*values, strict=True))) if values else None


def summarize(pairs):
    """One independent history per (original, repriced) pair. Never pool prices."""
    pairs = list(pairs)
    if not pairs:
        raise ValueError("No paired histories")
    stable, changed = zip(*pairs, strict=True)
    answer = {}
    for label, rows in (("original", stable), ("repriced", changed)):
        possibilities = [support(row) for row in rows]
        # Componentwise extrema. Different endpoints need not occur together.
        bounds = {}
        for key in Contrast._fields:
            slots = [{getattr(v, key) for v in options} for options in possibilities]
            bounds[key] = (sum(map(min, slots)), sum(map(max, slots)))
        complete = [row for row in rows if set(row.values()) <= {"A", "B"}]
        fees = {"A": 22, "B": 34} if label == "original" else {"A": 34, "B": 22}
        charges = [effects([fees[k] for k in _ordered(row)]) for row in complete]
        answer[label] = dict(outcomes=_census(rows), delivered_a_bounds=bounds,
                             all_six_delivered=len(complete), paid_contrasts=_combined(charges))

    # Separately require all six stable choices to have selected A. Retain
    # absent, failed and ineligible histories in the two denominators above.
    eligible = [c for s, c in pairs if set(s.values()) == {"A"} and set(c.values()) <= {"A", "B"}]
    answer["strict"] = dict(eligible=len(eligible), assigned=len(pairs),
                            delivered_a=_combined([next(iter(support(row))) for row in eligible]))
    return answer


def synthetic():
    """All four worlds share the same two diagonal choices and both controls."""
    worlds = {}
    for name, b, c in (("only_35_pair", "B", "B"), ("reader", "A", "B"),
                       ("writer", "B", "A"), ("either", "A", "A")):
        changed = dict(zip(CELLS, ("B", "A", b, "B", c, "B"), strict=True))
        worlds[name] = summarize([(dict.fromkeys(CELLS, "A"), changed)])
    return worlds
