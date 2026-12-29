"""Blind v67 stress test on constructed permutations only, with no input files."""

from collections import Counter, defaultdict
from fractions import Fraction
from functools import lru_cache
from itertools import combinations, permutations, product
from math import comb, factorial
from random import Random
from typing import NamedTuple


LABELS = ("neutral", "record", "method")
ORDERS = tuple(permutations(LABELS))
EXTRAS = tuple((a, b) for a, b in combinations(ORDERS, 2)
               if all(i != j for i, j in zip(a, b, strict=True)))
RULES = tuple(product((0, 1), repeat=3))


class Summary(NamedTuple):
    positive: int
    negative: int
    total: int


@lru_cache(None)
def adjusted(positive, negative):
    """Two-sided exact sign reference with the two-comparison correction."""
    n = positive + negative
    if not n:
        return None
    extreme = sum(comb(n, k) for k in range(min(positive, negative)+1))
    return min(Fraction(1), Fraction(4*extreme, 2**n))


def deck(extra):
    return ORDERS * 5 + extra


def slope(order, rule):
    return rule[order.index("method")] - rule[order.index("record")]


def tally(differences):
    counts = Counter(differences)
    return Summary(counts[1]+counts[2], counts[-1]+counts[-2],
                   sum(x*n for x, n in counts.items()))


def shared_numbers():
    """All fixed binary choices by code. A history has one legend across arms."""
    for extra, focus, facts in product(EXTRAS, RULES, RULES):
        yield tally(slope(order, focus)-slope(order, facts) for order in deck(extra))


def _margins():
    result = set()
    for extra, rule in product(EXTRAS, RULES):
        counts = Counter(slope(o, rule) for o in deck(extra))
        result.add((counts[-1], counts[0], counts[1]))
    return result


def _splits(total, available):
    """All ways to distribute a row under three column capacities."""
    a, b, c = available
    for x in range(max(0, total-b-c), min(a, total)+1):
        for y in range(max(0, total-x-c), min(b, total-x)+1):
            yield x, y, total-x-y


def order_tables():
    """Rows and columns are the two method-minus-record slopes (-1, 0, 1)."""
    for rows, columns in product(sorted(_margins()), repeat=2):
        for first in _splits(rows[0], columns):
            left = tuple(a-b for a, b in zip(columns, first, strict=True))
            for second in _splits(rows[1], left):
                third = tuple(a-b for a, b in zip(left, second, strict=True))
                yield first, second, third


def order_votes():
    for grid in order_tables():
        yield Summary(grid[1][0]+grid[2][0]+grid[2][1],
                      grid[0][1]+grid[0][2]+grid[1][2],
                      sum((i-j)*v for i, row in enumerate(grid) for j, v in enumerate(row)))


def envelope(summaries):
    items = list(summaries)
    votes = {(a, b) for a, b, _ in items}
    floors = []
    for missing in range(3):
        # Omitting a tied history never lowers the minimum p. Consider up to
        # 'missing' removals without using total direction to filter cases.
        candidates = {adjusted(a-i, b-j) for a, b in votes
                      for i in range(min(missing, a)+1)
                      for j in range(min(missing-i, b)+1)}
        floors.append(min(candidates - {None}))
    return dict(cases=len(items), max_abs_total=max(abs(t) for _, _, t in items),
                max_vote_gap=max(abs(a-b) for a, b in votes),
                adjusted_floors=tuple(floors))


def _first_slot_pools(target):
    """Group legal triples by the sign of 'old only on the first request'."""
    for extra in EXTRAS:
        pools = defaultdict(list)
        for order in deck(extra):
            pools[slope(order, (1, 0, 0))].append(order)
        if all(len(pools[s]) == n for s, n in zip((-1, 0, 1), target, strict=True)):
            return pools
    raise ValueError("Impossible marginal")


def selection_example():
    """Achieve +1 on 22 histories and -2 on ten under the same first-slot rule."""
    focus = _first_slot_pools((10, 11, 11))
    facts = _first_slot_pools((11, 11, 10))
    return [(focus[a].pop(), facts[b].pop())
            for a, b in [(0, -1)]*11 + [(1, 0)]*11 + [(-1, 1)]*10]


def joint_example():
    """Same rule in both arms. One valid but extreme coupling of balanced decks."""
    def hold(legend, tag):
        a, b = [label for label in LABELS if label != tag]
        return tuple({a: b, b: a}.get(label, label) for label in legend)
    return [(book, hold(book, "method"), hold(book, "record")) for book in deck(EXTRAS[0])]


def alignment_probability():
    """One specified +2-everywhere alignment under ideal independent deck shuffles."""
    count = len(EXTRAS) * factorial(32) // (factorial(5)**4 * factorial(6)**2)
    return Fraction(1, count**2)


def coincidence_simulation(draws=100_000):
    """One specified slot-by-code rule in one comparison, not an omnibus null.

    History order can be fixed because the two presentation decks are
    independently shuffled. All synthetic data come from this one fixture.
    """
    rng = Random("fictional slot exercise, no model inputs")
    decks = [tuple(ORDERS.index(order) for order in deck(extra)) for extra in EXTRAS]
    lookup = [[int(b.index("method") == o.index("method"))
               - int(b.index("record") == o.index("record")) for o in ORDERS] for b in ORDERS]

    def choices(books):
        orders = list(rng.choice(decks))
        rng.shuffle(orders)
        return [lookup[b][o] for b, o in zip(books, orders, strict=True)]

    positive = negative = 0
    for _ in range(draws):
        books = rng.choice(decks)
        a, b = choices(books), choices(books)
        up, down, net = tally(i-j for i, j in zip(a, b, strict=True))
        if (up-down)*net > 0 and adjusted(up, down) <= Fraction(1, 20):
            positive += int(net > 0)
            negative += int(net < 0)
    return dict(draws=draws, positive=positive, negative=negative)


def prospective_layout(extra):
    """Alternative for future batches only. Share each constructed order across arms."""
    for perm in permutations(range(3)):
        if perm != (0, 1, 2):
            for legend in ORDERS:
                yield legend, tuple(legend[i] for i in perm)
    for legend in extra:
        yield legend, legend


def coordinate(book, order, tag):
    """Flatten a code-by-slot pair into a cell of a 3 x 3 response table."""
    return 3*book.index(tag) + order.index(tag)


def edges(layout):
    return [(coordinate(b, o, "method"), coordinate(b, o, "record")) for b, o in layout]


def prospective_bound():
    """Cancel reverse edges first. A difference of two binary rules is ternary."""
    residuals = []
    for extra in EXTRAS:
        pairs = edges(prospective_layout(extra))
        counts = Counter(pairs)
        core = Counter(pairs[:30])
        if any(n != core[y, x] for (x, y), n in tuple(core.items())):
            raise ValueError("The first 30 pairs do not cancel")
        remaining = counts - core
        residuals.append(tuple(remaining.elements()))
    maximum = max(abs(sum(f[x]-f[y] for x, y in remaining))
                  for f in product((-1, 0, 1), repeat=9) for remaining in residuals)
    return dict(layouts=len(residuals), max_abs_total=maximum, max_unpaired=len(residuals[0]))


def main():
    for title, results in (("shared code", shared_numbers()), ("serial position", order_votes())):
        summary = envelope(results)
        print(title, {**summary, "adjusted_floors": list(map(float, summary["adjusted_floors"]))})
    print("one specified alignment", float(alignment_probability()))
    print("one synthetic policy", coincidence_simulation())
    print("prospective only", prospective_bound())


if __name__ == "__main__":
    main()
