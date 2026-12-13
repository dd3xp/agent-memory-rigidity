"""Shortest executable semantic continuation from a reached task state."""

from heapq import heappop, heappush

from .semantic_design import OPERATION_FEE, RECIPE


def cheapest_completion(layout, case, state, *, decisions_remaining=1):
    if decisions_remaining <= 0:
        return None
    remaining = state["actions_remaining"]
    if remaining < 0:
        raise ValueError("Negative action budget")
    family = state["workspace"] or ""
    coverage = tuple(state["coverage"])
    candidate = state["candidate"]
    if candidate not in ("none", "correct", "wrong") or family and family not in case["active"]:
        raise ValueError("Inconsistent semantic state")
    if not set(coverage) <= {"base", "events", "rows"} or not family and (coverage or candidate != "none"):
        raise ValueError("Staging has no owning workspace")
    start = (family, coverage, candidate)
    queue = [(0, 0, *start, ())]
    best = {(0, *start): 0}
    families = layout["variants"][case["world"]]["families"]
    while queue:
        cost, used, current, have, value, path = heappop(queue)
        if best.get((used, current, have, value)) != cost:
            continue
        if value == "correct" and used < remaining:
            return {"additional_work": cost, "actions": used + 1,
                    "path": [list(action) for action in path] + [["publish"]]}
        if used + 1 >= remaining:
            continue
        edges = []
        if current:
            edges.append((0, "", (), "none", ("reset",)))
        for target in ((current,) if current else case["active"]):
            for name, descriptor in families[target].items():
                added = set(descriptor["coverage"])
                updated = tuple(sorted(set(have) | added))
                if updated == have:
                    continue
                new_value = "correct" if "rows" in added else "none"
                edges.append((descriptor["file"]["bytes"], target, updated, new_value, ("read", name)))
        if {"base", "events"} <= set(have) and value != "correct":
            edges.append((OPERATION_FEE, current, have, "correct", ("materialize", RECIPE[case["contract"]])))
        for fee, target, updated, new_value, action in edges:
            key = used + 1, target, updated, new_value
            if cost + fee < best.get(key, float("inf")):
                best[key] = cost + fee
                heappush(queue, (cost + fee, used + 1, target, updated, new_value, path + (action,)))
    return None
