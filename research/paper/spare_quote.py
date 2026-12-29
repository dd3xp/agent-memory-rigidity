"""Separate route identity from the highest bill on public v64 task graphs.

Only the public generator and its feasible sets are used. No agent is queried.
All vectors and quote rows below use the generator's internal stream order.
"""
from collections import Counter
from itertools import permutations, product
import json

from rigidity_benchmark import awm64_design as design
from rigidity_benchmark import openness47_design as jobs
from research.paper.exchange_guard import enumerate_plans


WIDTHS = (2, 8, 16)
ORIGINAL = tuple((4 + rate, 4 - rate) for rate in jobs.RATES)
REFERENCE = ((3, 4), (3, 5), (5, 3), (5, 3), (5, 5), (4, 3), (7, 1))


def swap(table, i, j):
    rows = list(table)
    rows[i], rows[j] = rows[j], rows[i]
    return tuple(rows)


SWAPS = (swap(REFERENCE, 0, 5), swap(REFERENCE, 1, 5))


def bill(table, route):
    return sum(row[int(op)] for row, op in zip(table, route, strict=True))


def released_routes(group, width):
    task = jobs.task(group, item={"width": width, "changed": True})
    fees = enumerate_plans(task)
    index = [jobs.NAMES.index(name) for name in group["names"]]
    routes = {"".join(plan[i] for i in index): cost for plan, cost in fees.items()}
    if len(routes) != width or routes != {x: bill(ORIGINAL, x) for x in routes}:
        raise ValueError("Released schedule or canonical fee order changed")
    if routes[jobs.A] != 34 or routes[jobs.B] != 22:
        raise ValueError("Unexpected endpoint bills")
    others = tuple(sorted(routes.keys() - {jobs.A, jobs.B}))
    if any(not 22 < routes[x] < 34 for x in others):
        raise ValueError("Original endpoints must be unique")
    return others


def shared_row():
    (i,) = [k for k, (a, b) in enumerate(zip(jobs.A, jobs.B, strict=True)) if a == b]
    if ORIGINAL[i] != (4, 4) or jobs.A[i] != "0":
        raise ValueError("Expected the unused second entry in the shared row")
    return i


def one_quote(others):
    """Hold each component fee of both A and B fixed. Raise the free quote."""
    i = shared_row()
    initial = [[bill(ORIGINAL, x) for x in row if x[i] == "1"] for row in others]
    steps = {}
    for price in range(4, 8):
        hits = Counter(sum(fee + price - 4 > 34 for fee in costs) for costs in initial)
        tied = sum(any(fee + price - 4 == 34 for fee in costs) for costs in initial)
        steps[str(price)] = dict(
            tied_at_old=tied, above_old=len(others) - hits[0],
            routes_above_old={str(k): n for k, n in hits.items()},
        )
    return dict(shared_row=i + 1, affected=sum(bool(c) for c in initial), steps=steps)


def column_permutations():
    """Keep both column multisets and both endpoint bills."""
    columns = [sorted(set(permutations(col))) for col in zip(*ORIGINAL)]
    for first, second in product(*columns):
        table = tuple(zip(first, second, strict=True))
        if bill(table, jobs.A) == 34 and bill(table, jobs.B) == 22:
            yield table


def separation(options):
    """Allow any high tie for the upper bound. Require a unique cheapest B."""
    return frozenset(
        i for i, routes in enumerate(options)
        if routes and min(routes) > 22 and max(routes) > 34
    )


def coverage(others, candidates):
    # Billing is independent of the particular volume constraint once feasible.
    universe = set().union(*others)

    def charges(sheet):
        lookup = {x: bill(sheet, x) for x in universe}
        return [tuple(lookup[x] for x in options) for options in others]

    possible = Counter()
    reachable = set()
    for table in candidates:
        hits = separation(charges(table))
        possible[len(hits)] += 1
        reachable.update(hits)

    anchor = charges(REFERENCE)
    if any(any(not 22 < fee < 34 for fee in row) for row in anchor):
        raise ValueError("Reference must preserve both unique endpoints")
    swapped = []
    for table in SWAPS:
        costs = charges(table)
        if any(any(c <= 22 or (c >= 34 and c != 35) for c in row)
               or row.count(35) > 1 for row in costs):
            raise ValueError("Swapped bills must leave B alone at 22 and at most one 35 above A")
        swapped.append(separation(costs))
    left, right = swapped
    if left | right != reachable:
        raise ValueError("Witness pair does not cover the reachable set")
    return dict(
        best_single=max(possible), union_all=len(reachable),
        sheets_by_coverage={str(k): n for k, n in possible.items()},
        only_first=len(left - right), only_second=len(right - left),
        both=len(left & right), neither=len(others) - len(left | right),
    )


def compare_routes(others):
    """Check route identity, not just hit counts, across the two constructions."""
    single = list(ORIGINAL)
    single[shared_row()] = (4, 7)
    size = Counter()
    for routes in others:
        raised = {x for x in routes if bill(single, x) > 34}
        hits = [{x for x in routes if bill(table, x) > 34} for table in SWAPS]
        if hits[0] & hits[1] or raised != hits[0] | hits[1]:
            raise ValueError("The swaps must partition exactly the same alternatives")
        size[len(raised)] += 1
    return dict(task_route_pairs_above_old=sum(k * n for k, n in size.items()),
                exact_partition_tasks=sum(size.values()))


def calculate():
    groups = design.replica()["schedule"]
    candidates = tuple(column_permutations())
    if not all(s in candidates for s in (ORIGINAL, REFERENCE, *SWAPS)):
        raise ValueError("Witness changed price counts or route totals")
    out = {}
    for width in WIDTHS:
        others = [released_routes(group, width) for group in groups]
        out[str(width)] = dict(
            single_fee=one_quote(others), matched=coverage(others, candidates),
            agreement=compare_routes(others),
        )
    return dict(
        source="v64", kind="offline_design_only", tasks_per_width=len(groups),
        columns=jobs.ORDERS, original=ORIGINAL, reference=REFERENCE,
        swapped_rows_one_based=[[1, 6], [2, 6]], candidates=len(candidates), widths=out,
    )


if __name__ == "__main__":
    print(json.dumps(calculate(), sort_keys=True, indent=2))
