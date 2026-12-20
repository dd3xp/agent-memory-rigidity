"""Decision counts for alternative offline design sketches. No seeds or runtime configuration."""
from collections import Counter
from itertools import product

ARMS = ("facts", "note")
MIRRORS = ("old", "other")
LOCAL = ("neither", "east", "west")
ALL = (*LOCAL, "both")
SOURCES = {"full": 4, "compact": 8, "one_width": 12}
LEARNING = 2 * 2 + 1  # Two older tasks of at most two decisions each, then one write.


def order_block(owner):
    """Position in the four-order cycle, not a data seed."""
    return owner % 4


def cells(design, owner):
    """All states have paid the lookup before the final decision. Old and other name the cheap site."""
    if design not in SOURCES or type(owner) is not int or not 0 <= owner < SOURCES[design]:
        raise ValueError("Unknown sketch or source position")
    goals = ALL if design == "full" else LOCAL
    yield from product([1], ["shared"], ["tie"], goals, ARMS)
    widths = [2 + owner % 3] if design == "one_width" else range(2, 5)
    for width in widths:
        yield from product([width], ["distinct"], MIRRORS, goals, ARMS)
        if design != "compact":
            yield from product([width], ["copies"], MIRRORS, goals, ARMS)
        elif width == 4:
            # Each old order has one source per side. These are design positions, not run order.
            side = (order_block(owner) + owner // 4) % 2
            yield from product([width], ["copies"], MIRRORS, ("neither", LOCAL[1+side]), ARMS)


def allocation(design, ceiling=444):
    n = SOURCES[design]
    totals, support, blocks = [], Counter(), Counter()
    for owner in range(n):
        roster = list(cells(design, owner))
        assigned = set(roster)
        if len(assigned) != len(roster):
            raise ValueError("Duplicate assignment")
        for width, panel, price, goal, arm in assigned:
            roles = ["tie"] if width == 1 else MIRRORS
            if (price not in roles or not all((width, panel, r, g, a) in assigned
                    for r, g, a in product(roles, {"neither", goal}, ARMS))):
                raise ValueError("Lost a price twin, note arm or stable control")
            if panel == "copies" and (width, "distinct", price, goal, arm) not in assigned:
                raise ValueError("Copies require a within-source matched menu")
        totals.append(len(roster))
        for width, panel, goal in {(w, p, g) for w, p, _, g, _ in roster}:
            cell = f"{width}-{panel}-{goal}"
            support[cell] += 1
            blocks[cell, order_block(owner)] += 1
    if any(4 * blocks[k, b] != count for k, count in support.items() for b in range(4)):
        raise ValueError("Imbalanced old order assignments")
    total = sum(totals) + n*LEARNING
    if total > ceiling or len(set(totals)) != 1:
        raise ValueError("Budget exceeded or unbalanced source loads")
    return dict(sources=n, acquisition_cap=n*LEARNING, evaluations_per_source=totals[0],
                decision_cap=total, source_support=support)
