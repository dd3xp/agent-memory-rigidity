"""Offline diagnostics for effective breadth under a fixed, three-pick interface."""
from collections import Counter, defaultdict
from itertools import product
import json


# Each group has the old option, one rival, five further options and five mirrors.
BLOCKS = ((51, 53, 57, 59, -983), (139, 142, 146, 150, 152), (202, 204, 206, 215, -827))
TOLERANCES = (0, 3, 16, 36, 92)
WIDTHS = (1, 8, 64, 120, 176)
OLD = (0, 0, 0)
RIVAL = (1, 1, 1)
CANDIDATES = tuple(product(range(12), repeat=3))


def require(ok):
    if not ok:
        raise ValueError("Three-pick identification check failed")


def table(changed, many):
    """Rows are (signed deviation, price). The two tariffs swap only C's mirror prices."""
    if type(changed) is not bool or type(many) is not bool:
        raise ValueError("Expected a price condition and a tariff type")
    factors = []
    for part, block in enumerate(BLOCKS):
        offsets = [0, 1] + [4*sign*i for sign in (1, -1) for i in block]
        bonus = [8]*5 + [6]*5
        if many and part == 2:
            bonus.reverse()
        prices = [4, 8] + bonus
        factors.append(tuple((v, 12-p if changed else p) for v, p in zip(offsets, prices, strict=True)))
    return tuple(factors)


def evaluate(rows):
    return {plan: tuple(sum(rows[g][i][k] for g, i in enumerate(plan)) for k in (0, 1))
            for plan in CANDIDATES}


def totals_by_error(feasible):
    histogram = defaultdict(list)
    for delta, fee in feasible.values():
        histogram[abs(delta)].append(fee)
    return {k: (len(values), sum(values)) for k, values in histogram.items()}


def distance(p, q):
    return sum(i != j for i, j in zip(p, q, strict=True))


def row_checks(first, second):
    require(first[:2] == second[:2])
    require(first[2][:2] == second[2][:2])
    for a, b in zip(first, second, strict=True):
        require([v for v, _ in a] == [v for v, _ in b])
        require(Counter((abs(v), p) for v, p in a) == Counter((abs(v), p) for v, p in b))
        require(sum(v*p for v, p in a) == sum(v*p for v, p in b))


def components(values):
    # Single-group edits only. Invalid intermediate choices cannot serve as bridges.
    unseen = set(values)
    old = None
    other = []
    while unseen:
        queue = [unseen.pop()]
        degree_sum = 0
        for item in queue:
            for axis in range(3):
                for x in range(12):
                    if x == item[axis]:
                        continue
                    candidate = item[:axis] + (x,) + item[axis+1:]
                    if candidate in values:
                        degree_sum += 1
                    if candidate in unseen:
                        queue.append(candidate)
                        unseen.remove(candidate)
        require(degree_sum % 2 == 0)
        if OLD in queue:
            old = sorted(queue)
        else:
            other.append((len(queue), degree_sum//2))
    expected = [OLD] if len(values) == 1 else list(product((0, 1), repeat=3))
    require(old == expected)
    return dict(old_component_size=len(old), additional_components=[
        dict(nodes=n, edges=e) for n, e in sorted(other)])


def audit(changed):
    rows = [table(changed, many) for many in (False, True)]
    row_checks(*rows)
    values = [evaluate(v) for v in rows]
    require(len(values[0]) == len(values[1]) == 1728)
    require(Counter(p for _, p in values[0].values()) == Counter(p for _, p in values[1].values()))
    require(all(values[0][k][0] == values[1][k][0] for k in CANDIDATES))
    previous = set()
    summary = []
    for limit, width in zip(TOLERANCES, WIDTHS, strict=True):
        panels = [{k: v for k, v in d.items() if abs(v[0]) <= limit} for d in values]
        first, second = panels
        require(previous < first.keys() == second.keys() and len(first) == width)
        require(totals_by_error(first) == totals_by_error(second))
        require(OLD in first and (RIVAL in first) == (width > 1))
        if width == 1:
            require(first == second and first[OLD] == (0, 24 if changed else 12))
        for k in first:
            if max(k) <= 1:
                require(first[k] == second[k])
            else:
                require(min(k) >= 2 and distance(k, OLD) == distance(k, RIVAL) == 3)
        if width > 8:
            require(all(len(set(group)) == 12 for group in zip(*first)))
        graph = components(first)
        for many, v in enumerate(panels):
            paid = Counter(p for _, p in v.values())
            old = v[OLD][1]
            optimum = min(paid)
            require(old == (24 if changed else 12))
            if width >= 8:
                require(min(paid) == 12 and max(paid) == 24)
                require(paid[old] == 1)
                require(paid[12] == (1 + (width-8)//2 if many and changed else 1))
                require(v[RIVAL][1] == 36-old)
            summary.append(dict(graph=graph, changed=changed, many=bool(many), tolerance=limit, width=width,
                                price_counts={str(k): paid[k] for k in sorted(paid)},
                                optimal_count=paid[optimum], old_excess=old-optimum,
                                sum_cost=sum(p for _, p in v.values())))
        previous = first.keys()
    return summary


def certify():
    return dict(offline_only=True, model_calls=0, candidates=len(CANDIDATES), groups=len(BLOCKS),
                choices_per_group=12, cells=audit(False)+audit(True))


if __name__ == "__main__":
    print(json.dumps(certify(), sort_keys=True, indent=2))
