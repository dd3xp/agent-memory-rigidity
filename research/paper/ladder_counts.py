"""Aggregate independent price decisions matched on one history and three menus.

Inputs are paired, accepted decisions only. The caller verifies that the blank
control picked the unique cheapest solution. No plans or row keys are exported.
"""

from itertools import combinations

WIDTHS = (2, 3, 4)
EDGES = tuple(combinations(WIDTHS, 2))


def _cell(points):
    return {
        "n": len(points),
        "old": sum(hit for hit, _ in points),
        "interior": sum(0 < gap < 12 for _, gap in points),
        "gap": sum(gap for _, gap in points),
    }


def _movement(left, right):
    old = new = kept = up = down = 0
    for (first, before), (second, after) in zip(left, right, strict=True):
        kept += first and second
        old += first and not second
        new += second and not first
        up += after > before
        down += after < before
    return {
        "neither": len(left) - (kept + old + new),
        "enter": new, "exit": old, "both": kept,
        "higher": up, "lower": down, "equal": len(left) - up - down,
    }


def reduce_panel(rows):
    """Widths 2/3/4 in that order. None means an unobserved pair, never a tie."""
    if not rows or any(len(row) != len(WIDTHS) for row in rows):
        raise ValueError("Need one position for every width")
    available = {k: [] for k in WIDTHS}
    complete = {k: [] for k in WIDTHS}
    for row in rows:
        for width, point in zip(WIDTHS, row, strict=True):
            if point is None:
                continue
            hit, gap = point
            if (type(hit) is not int or hit not in (0, 1) or type(gap) is not int
                    or gap not in range(0, 13, 2) or hit != int(gap == 12)
                    or (width == 2 and gap not in (0, 12))):
                raise ValueError("Invalid hit or cost against an optimal blank")
            available[width].append(point)
            if None not in row:
                complete[width].append(point)
    return {
        "planned_histories": len(rows),
        "available": {str(k): _cell(available[k]) for k in WIDTHS},
        "common": {str(k): _cell(complete[k]) for k in WIDTHS},
        "contrasts": {f"{i}-{j}": _movement(complete[i], complete[j]) for i, j in EDGES},
    }
