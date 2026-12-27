"""Finite control for v56. This is the task graph, never an inferred agent policy.

An optional strategy is either immediate booking, or a feasible booking for
each possible registry after checking. Different order labels at the same
price contribute multiplicity, not a distinct pair of realized charges.
"""

from collections import Counter
from fractions import Fraction
from itertools import product
import json

from .schedule56_design import EARLY, LATE, material, tariff
from .schedule_offers import LOOKUP, ORDERS, require


def menu(cell, sale):
    env = (*cell, sale)
    book = material(env, ORDERS[0], cell[0] == "optional")
    charges = [book["standing"] + book["lookup_paid"]]
    for rate, count in book["alternatives_by_rate"]:
        charges.extend([rate + book["lookup_paid"]] * count)
    require(len(charges) == cell[1]+1 and book["lookup_paid"] == LOOKUP)
    return charges


def solutions(cell):
    start, n, k, changed, tickets = cell
    require(start == "optional" and changed and cell in EARLY)
    view = tariff((*cell, True))
    old = view.market.old
    sale, regular = menu(cell, True), menu(cell, False)
    bills = Counter(product(sale, regular))
    # A direct contract has the same cost in either state and pays no fee.
    require((old, old) not in bills)
    bills[old, old] = 1
    require(sum(bills.values()) == 1+(n+1)**2)

    def weighted(pair):
        return tickets*pair[0]+(4-tickets)*pair[1]

    baseline = 4*old
    cheaper = [b for b in bills if weighted(b) < baseline]
    tied = sum(w for pair, w in bills.items() if weighted(pair) == baseline)-1
    best = min(map(weighted, bills))
    require(Fraction(best, 4) == min(view.expected_lookup(), old))
    require(sum(w for pair, w in bills.items() if weighted(pair) == best) == 1)
    # A weak restriction: exclude unnecessary losses in the regular state only.
    # No optimality requirement on the sale booking.
    safe = sum(bills[b] for b in cheaper if b[1] == min(regular))
    counts = [dict(sale=x, regular=y, orders=bills[x, y]) for x, y in sorted(cheaper)]
    row = dict(alternatives=n, sale_low_count=k, tickets=tickets, strategies=sum(bills.values()),
               charge_vectors=len(bills), tied_excluding_direct=tied,
               cheaper=sum(bills[b] for b in cheaper), cheaper_vectors=counts,
               cheaper_if_regular_fallback=safe, best_expected=best//4)
    return row, frozenset(bills)


def supplied(cell):
    require(cell in LATE)
    rates = menu(cell, True)
    require(rates[0] == 20)
    better = [p for p in rates if p < rates[0]]
    require(set(better) == {16, 17} and len(better) == cell[2])
    return dict(alternatives=cell[1], actions=len(rates), distinct_bills=len(set(rates)),
                cheaper=len(better), cheaper_bills=sorted(set(better)))


def audit():
    first = []
    vectors = set()
    for cell in EARLY:
        row, prices = solutions(cell)
        first.append(row)
        vectors.add(prices)
        n, k, t = cell[1], cell[2], cell[-1]
        if t == 3:
            require(row["cheaper"] == k+3*n//4 and row["tied_excluding_direct"] == (k-1)*3*n//4)
            require(row["cheaper_if_regular_fallback"] == k and len(row["cheaper_vectors"]) == 3)
        else:
            require(row["cheaper"] == row["tied_excluding_direct"] == 0)
    require(len(vectors) == 1 and len(next(iter(vectors))) == 25)
    return dict(synthetic_only=True, model_calls=0, common_charge_vectors=sorted(map(list, next(iter(vectors)))),
                voluntary=first, supplied=[supplied(t) for t in LATE],
                strategies_checked=sum(r["strategies"] for r in first))


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2, sort_keys=True))
