"""Descriptive mirror pairs. No new criterion or significance test.

For each history and presentation, classify the cost difference from actions
on the same job. Then link the two prices before counting histories.
"""

from collections import Counter
from itertools import product

from .rollup_cue_score import COMPARISONS, _observations
from .rollup_cues import CELLS
from .schedule_offers import require


CATEGORIES = ("letter_costly", "row_costly", "both_costly", "neither_costly")
STATES = ("higher", "lower", "same", "nondelivery", "unknown")


def category(cell):
    """Name and row policies each either agree with the cheap role or oppose it."""
    price, name, row = cell
    if name == row:
        return "neither_costly" if name == price else "both_costly"
    return "row_costly" if name == price else "letter_costly"


def difference(focus, ref):
    if focus is None or ref is None:
        return "unknown"
    if not focus[0] or not ref[0]:
        return "nondelivery"
    diff = focus[1] - ref[1]
    require(diff in (-12, 0, 12))
    return {12: "higher", -12: "lower", 0: "same"}[diff]


def _table(counts):
    """Rows are original, columns repriced. One entry per history."""
    require(set(counts) <= set(product(STATES, repeat=2)) and sum(counts.values()) == 32)
    joint = sum(n for pair, n in counts.items() if set(pair) <= set(STATES[:3]))
    return dict(histories=sum(counts.values()), all_four_delivered=joint,
                higher_both=counts["higher", "higher"], lower_both=counts["lower", "lower"],
                original_by_repriced=[[counts[i, j] for j in STATES] for i in STATES])


def mirrors(groups, panels):
    owners = [g["owner"] for g in groups]
    require(len(owners) == 32 and set(owners) == set(panels) == set(range(1, 33)))
    labels = {(category(c), c[0]): c for c in CELLS}
    require(set(labels) == set(product(CATEGORIES, (False, True))))
    histories = [_observations(g, panels[g["owner"]]) for g in groups]
    output = {}
    for focus, ref in COMPARISONS:
        counts = {label: Counter() for label in CATEGORIES}
        for history in histories:
            for label in CATEGORIES:
                cells = [labels[label, c] for c in (False, True)]
                outcomes = tuple(difference(history[focus][c], history[ref][c]) for c in cells)
                counts[label][outcomes] += 1
        output[focus+"_vs_"+ref] = {k: _table(v) for k, v in counts.items()}
    return dict(states=list(STATES), comparisons=output)
