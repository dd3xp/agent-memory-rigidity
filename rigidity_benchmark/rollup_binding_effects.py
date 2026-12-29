"""Choice and cost contrasts for the offline card intervention. No fitted data."""

from itertools import product

from .rollup_card_bindings import ALPHABETS, CARDS, DIRECTIONS


PRICES = ("stable", "changed")
CELLS = tuple(product(PRICES, CARDS, ALPHABETS, DIRECTIONS))
GAPS = ("rejected", "absent", "unknown", "unissued")
CHOICES = ("A", "B")
BILLS = {"stable": {"A": 22, "B": 34}, "changed": {"A": 34, "B": 22}}


def _pair(first, second, price):
    """Only compare choices on joint delivery. Missing ends never earn cheap credit."""
    possible = {k: (1, 0) for k in GAPS}
    possible.update(A=(1,), B=(0,))
    scores = [x-y for x, y in product(possible[first], possible[second])]
    effect = cost = None
    if first in CHOICES and second in CHOICES:
        effect, = scores
        cost = BILLS[price][first] - BILLS[price][second]
        if cost != effect * (12 if price == "changed" else -12):
            raise ValueError("Inconsistent cost orientation")
    return dict(score=effect, bounds=(min(scores), max(scores)), bill_keep_minus_reverse=cost)


def _combine(terms):
    """Disjoint signed comparisons. Extrema need not be jointly attainable across outputs."""
    low = high = 0
    complete, total = True, 0
    for sign, comparison in terms:
        ends = [sign*x for x in comparison["bounds"]]
        low += min(ends)
        high += max(ends)
        if comparison["score"] is None:
            complete = False
        else:
            total += sign*comparison["score"]
    return dict(score=total if complete else None, bounds=(low, high))


def contrast(panel):
    """One unit is a full practice history. No tests on repeated cells."""
    if set(panel) != set(CELLS) or any(v not in CHOICES + GAPS for v in panel.values()):
        raise ValueError("Expected one classified outcome per cell")
    arms = {}
    for arm in CARDS:
        along = {}
        for alphabet in ALPHABETS:
            pairs = {}
            for price in PRICES:
                values = [panel[price, arm, alphabet, k] for k in DIRECTIONS]
                pairs[price] = _pair(*values, price)
            along[alphabet] = dict(**_combine([(1, pair) for pair in pairs.values()]),
                                   by_price=pairs)
        arms[arm] = dict(**_combine([(1, along["overlap"]), (-1, along["separate"])]),
                         by_alphabet=along)
    differential = _combine([(1, arms["procedure"]), (-1, arms["awm_rule"])])
    return dict(arms=arms, differential=differential,
                gaps={s: sum(v == s for v in panel.values()) for s in GAPS})


def witness(policy):
    """Purely synthetic responses. A keeps the practice pattern, B reverses it."""
    if policy not in ("price", "literal", "rank", "both_literal", "demo_opposite"):
        raise ValueError("Unknown synthetic policy")
    panel = {}
    for cell in CELLS:
        price, arm, alphabet, direction = cell
        cheap = "A" if price == "stable" else "B"
        same = "A" if direction == "keep" else "B"
        literal = alphabet == "overlap"
        if ((policy == "both_literal" and literal) or
                (arm == "procedure" and (policy == "rank" or (policy == "literal" and literal)))):
            panel[cell] = same
        elif policy == "demo_opposite" and arm == "awm_rule" and literal:
            panel[cell] = "B" if same == "A" else "A"
        else:
            panel[cell] = cheap
    return panel
