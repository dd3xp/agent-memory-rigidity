"""Construct exact roll-up tasks. No agent calls, notes or observed outcomes."""

from collections import Counter, deque
from itertools import product
from pathlib import Path

from .record_semantics import materialize
from .runner import save


# First two streams support the saved plan. Third supports a single edit.
# These positions describe the design, never an agent-visible presentation order.
OLD = "1100000"
STABLE, CHANGED = 20, 22
HISTORY = (9, 11, 4, 4, 4, 6, 15)
LAYOUTS = {
    (1, 1): (9, 11, 2, 4, 4, 8, 15),
    (2, 1): (9, 11, 2, 4, 4, 10, 13),
    (2, 2): (9, 11, 2, 2, 5, 10, 14),
    (3, 1): (9, 11, 2, 3, 3, 10, 15),
    (3, 2): (9, 11, 2, 2, 5, 8, 16),
    (4, 1): (9, 11, 2, 4, 7, 10, 10),
    (4, 2): (9, 11, 2, 2, 7, 10, 12),
}
PLANS = tuple("".join(p) for p in product("01", repeat=len(OLD)))
ORDERS = {"0": "latest_state", "1": "visible_events"}


def release(weights, plan):
    """Seven real event streams. Publish only the sum of their released rows."""
    if len(weights) != len(OLD) or plan not in PLANS:
        raise ValueError("Expected seven streams and one order for each")
    total = 0
    for index, (w, bit) in enumerate(zip(weights, plan)):
        if type(w) is not int or w <= 0:
            raise ValueError("Stream credit must be a positive integer")
        base = dict(id=str(index), visible=True, value=w)
        update = dict(base, visible=False, value=0)
        rows = materialize([base], [update], ORDERS[bit])
        total += sum(row["value"] for row in rows)
    return total


def neighbors(plan):
    for j, bit in enumerate(plan):
        yield plan[:j] + ("1" if bit == "0" else "0") + plan[j+1:]


def distances(seeds):
    """Unweighted distance under single-stream edits, before any submission."""
    queue = deque(seeds)
    costs = dict.fromkeys(seeds, 0)
    while queue:
        node = queue.popleft()
        for other in neighbors(node):
            if other not in costs:
                costs[other] = costs[node]+1
                queue.append(other)
    return costs


def invert(plan):
    return plan.translate(str.maketrans("01", "10"))


def characterize(weights, width, n_edits):
    if len(set(weights)) != 6 or max(weights) >= STABLE:
        raise ValueError("Each layout must repeat exactly one value and have no single-item solution")
    if sum(weights) != 53 or weights[:2] != (9, 11):
        raise ValueError("Changed mass or old streams")
    totals = {p: release(weights, p) for p in PLANS}
    for plan, total in totals.items():
        if sum(x*int(y) for x, y in zip(weights, plan)) != total:
            raise ValueError("Physical release differs from subset total")
    out = dict(weights=weights, width=width, one_edit_repairs=n_edits)
    for key, target in (("stable", STABLE), ("changed", CHANGED)):
        winners = [s for s in PLANS if totals[s] == target]
        if len(winners) != width or (OLD in winners) != (key == "stable"):
            raise ValueError("Wrong success set")
        cost = distances(winners)
        if cost[OLD] != int(key == "changed"):
            raise ValueError("Unmatched minimum edit distance")
        near = sorted(set(neighbors(OLD)).intersection(winners))
        if len(near) != (n_edits if key == "changed" else 0):
            raise ValueError("Wrong one-edit neighborhood")
        mirror = [s for s in PLANS if totals[s] == sum(weights)-target]
        if mirror != sorted(invert(s) for s in winners):
            raise ValueError("Complement changed the set of repairs")
        out[key] = dict(target=target, plans=winners, one_edit=near,
                        mirrored_target=sum(weights)-target, mirrored_plans=mirror,
                        old_distance=cost[OLD], all_distances=dict(sorted(Counter(cost.values()).items())))
    return out


def certify():
    initial = {p: release(HISTORY, p) for p in PLANS}
    history = [p for p in PLANS if initial[p] == STABLE]
    if [p for p in PLANS if initial[p] == sum(HISTORY)-STABLE] != [invert(OLD)]:
        raise ValueError("Acquisition complement must have a unique correct plan")
    if history != [OLD] or sum(HISTORY) != 53:
        raise ValueError("Acquisition must have a unique correct plan")
    if set(LAYOUTS) != {(k, r) for k in range(1, 5) for r in range(1, min(k, 2)+1)}:
        raise ValueError("Missing layout or impossible crossing")
    rows = [characterize(w, *key) for key, w in LAYOUTS.items()]
    return dict(model_calls=0, plans_per_layout=len(PLANS), records_per_layout=14,
                releases_evaluated=len(PLANS)*(1+len(rows)),
                holdout_goal_checks=len(PLANS)*len(rows)*4,
                history=dict(weights=HISTORY, target=STABLE, solutions=history,
                             mirrored_target=sum(HISTORY)-STABLE, mirrored_plan=invert(OLD)),
                cells=rows)


if __name__ == "__main__":
    from argparse import ArgumentParser
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    save(parser.parse_args().output, certify())
