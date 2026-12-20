"""Which menu-width contrasts have within-panel support in the proposed v35 grid?

Enumerate layouts only. Neither model outcomes nor future assignment seeds enter.
"""
from argparse import ArgumentParser
from collections import Counter
from itertools import combinations, product
from pathlib import Path

from .bank_exposure import templates
from .runner import load, save


WIDTHS = (1, 2, 3, 4)


def components(layout):
    """Link two widths when the same panel tests both of them."""
    pending = set(WIDTHS)
    out = []
    while pending:
        seen = {min(pending)}
        last = set()
        while last != seen:
            last = seen.copy()
            for widths in layout:
                if seen.intersection(widths):
                    seen.update(widths)
        out.append(sorted(seen))
        pending.difference_update(seen)
    return out


def coverage(edges, layout):
    counts = Counter((target, width)
                     for edge, subset in zip(edges, layout, strict=True)
                     for target in edge for width in subset)
    return len(counts)


def witness(layout):
    """Two different laws agree at every observed panel-width cell."""
    left, right = components(layout)
    declared = {p for p, widths in enumerate(layout) if set(widths) == set(left)}
    cells = [(p, width) for p, widths in enumerate(layout) for width in widths]
    by_panel = [int(p in declared) for p, _ in cells]
    by_width = [int(width in left) for _, width in cells]
    if by_panel != by_width or set(by_panel) != {0, 1}:
        raise ValueError("The proposed grid needs a distinct identifiability analysis")
    return dict(layout=layout, components=[left, right],
                panel_rule=[1+p for p in sorted(declared)], width_rule=left,
                observed_bits=by_panel,
                matched_panels={f"{a}-{b}": sum(a in s and b in s for s in layout)
                                for a, b in combinations(WIDTHS, 2)})


def layout_report(plan):
    proposed = {tuple(map(tuple, t["widths"])) for t in templates(plan)}
    edges = [row["edge"] for row in plan["schedule"]]
    options = tuple(combinations(WIDTHS, 2))
    counts, full, mixing = Counter(), set(), set()
    for layout in product(options, repeat=4):
        if any(sum(w in s for s in layout) != 2 for w in WIDTHS):
            continue
        missing = 16 - coverage(edges, layout)
        joined = len(components(layout)) == 1
        counts[(joined, missing)] += 1
        if not missing:
            full.add(layout)
        if joined:
            mixing.add(layout)
    if full != proposed or full.intersection(mixing):
        raise ValueError("Unexpected coverage geometry")
    checks = [witness(layout) for layout in sorted(full)]
    # Any additional cell in these balanced designs has to cross the two groups.
    enlarged = set()
    for layout in full:
        for p, widths in enumerate(layout):
            for w in set(WIDTHS).difference(widths):
                candidate = layout[:p]+(tuple(sorted((*widths, w))),)+layout[p+1:]
                if len(components(candidate)) != 1 or coverage(edges, candidate) != 16:
                    raise ValueError("Additional width failed to connect both halves")
                enlarged.add(candidate)
    per_cell = len(edges[0])*4*3
    return dict(model_calls=0, outcome_data=False, design_only=True,
                panel_target_pairs=edges, decisions_per_panel_width=per_cell,
                layouts_before_width_balance=len(options)**4,
                balanced=sum(counts.values()), connected=len(mixing),
                histogram=[dict(connected=j, missing=m, layouts=n)
                           for (j, m), n in sorted(counts.items())],
                exact_coverage=checks,
                additional_cell=dict(distinct_extensions=len(enlarged),
                                     decisions=9*per_cell, authorized=False),
                all_widths_per_panel=dict(decisions=16*per_cell, authorized=False))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, layout_report(load(args.plan)))
