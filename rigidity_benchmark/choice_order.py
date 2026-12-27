"""Exact two-stage costs under fixed terminal choices, with no behavior data."""

from collections import Counter
from itertools import product
import json


LEVELS = (1, 2, 4, 8)
ORDERS = ("row", "column")
ACTIONS = tuple(range(9))
PLANS = tuple(product(ACTIONS, repeat=2))
POLICIES = {
    "repeat": ((0, 0),)*8,
    "partial": tuple((i, 0) for i in ACTIONS[1:]),
    "alternative": ((1, 1),)*8,
    "all_nonzero": tuple(product(ACTIONS[1:], repeat=2)),
    "all_plans": PLANS,
}
COSTS = ("bill", "first", "second", "total")


def require(condition):
    if not condition:
        raise ValueError("Inconsistent two-stage graph")


def board(k, changed):
    require(k in LEVELS and type(changed) is bool)
    costs = dict.fromkeys(PLANS, 42)
    costs[0, 0] = 34 if changed else 18
    for column in ACTIONS[1:]:
        row = 1 + (column-1) % k
        costs[row, column] = 22
    return costs


def flow(costs, order):
    require(set(costs) == set(PLANS))
    axis = ORDERS.index(order)
    buckets = {i: [p for p in PLANS if p[axis] == i] for i in ACTIONS}
    best = [min(costs[p] for p in buckets[i]) for i in ACTIONS]
    floor = min(best)
    transitions = {}
    for p in PLANS:
        v = best[p[axis]]
        first, second = v-floor, costs[p]-v
        require(first >= 0 and second >= 0 and first+second == costs[p]-floor)
        transitions[p] = dict(bill=costs[p], first=first, second=second, total=first+second)
    return best, transitions


def totals(traces, plans):
    result = {key: sum(traces[p][key] for p in plans) for key in COSTS}
    return dict(n=len(plans), **result)


def summarize(costs, order):
    best, traces = flow(costs, order)
    groups = {key: totals(traces, plans) for key, plans in POLICIES.items()}
    delta = {key: groups["repeat"][key]-groups["partial"][key] for key in COSTS}
    require(delta["first"] + delta["second"] == delta["total"] == delta["bill"])
    return dict(best_after=best, optimal_starts=best.count(min(best)),
                below_old_starts=sum(x < costs[0, 0] for x in best),
                groups=groups, repeat_minus_partial=delta)


def derive():
    rows = []
    for changed, k in product((False, True), LEVELS):
        costs = board(k, changed)
        old = costs[0, 0]
        require(Counter(costs.values()) == {old: 1, 22: 8, 42: 72})
        row, column = (summarize(costs, order) for order in ORDERS)
        for name in POLICIES:
            for key in ("n", "bill", "total"):
                require(row["groups"][name][key] == column["groups"][name][key])
        require(row["best_after"].count(22) == k and column["best_after"].count(22) == 8)
        require(row["repeat_minus_partial"]["first"] == k*20 - 8*(42-old))
        require(column["repeat_minus_partial"]["first"] == 0)
        rows.append(dict(k=k, changed=changed, incumbent=old, plans=len(costs),
                         cheaper=sum(v < old for v in costs.values()),
                         row=row, column=column))
    return dict(synthetic=True, model_calls=0, records=rows)


if __name__ == "__main__":
    print(json.dumps(derive(), indent=2, sort_keys=True))
