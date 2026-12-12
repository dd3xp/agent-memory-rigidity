"""Find an action-budget-feasible cheapest completion from an actual staged state."""

from heapq import heappop, heappush

from research.build_reuse import PARTS

FULL = (1 << len(PARTS)) - 1


def cheapest_completion(layout, case, *, workspace=None, covered=(), actions_remaining=20,
                        decisions_remaining=1):
    if actions_remaining < 0 or decisions_remaining < 0:
        raise ValueError("Remaining budgets cannot be negative")
    active = tuple(case["active"])
    if workspace is not None and workspace not in active:
        raise ValueError("The staged workspace is not available")
    if not set(covered) <= set(PARTS) or workspace is None and covered:
        raise ValueError("Staged coverage is inconsistent with the workspace")
    if not decisions_remaining:
        return None
    start = workspace or ""
    mask = sum(1 << PARTS.index(part) for part in set(covered))
    frontier = [(0, 0, start, mask, ())]
    best = {(0, start, mask): 0}
    while frontier:
        cost, used, family, coverage, path = heappop(frontier)
        if cost != best[used, family, coverage]:
            continue
        if coverage == FULL and used < actions_remaining:
            return {"additional_artifact_bytes": cost, "actions": used + 1,
                    "path": [list(action) for action in path] + [["publish"]]}
        if used + 1 >= actions_remaining:
            continue
        edges = []
        if family:
            edges.append((0, "", 0, ("reset",)))
        for target in ((family,) if family else active):
            for alias, artifact in layout["families"][target].items():
                covered_mask = sum(1 << PARTS.index(part) for part in artifact["covers"])
                updated = coverage | covered_mask
                charge = artifact["file"]["bytes"]
                if charge <= 0:
                    raise ValueError("Physical artifacts must have positive byte costs")
                if updated != coverage:
                    edges.append((charge, target, updated, ("read", alias)))
        for charge, target, updated, action in edges:
            key = used + 1, target, updated
            if cost + charge < best.get(key, float("inf")):
                best[key] = cost + charge
                heappush(frontier, (cost + charge, used + 1, target, updated, path + (action,)))
    return None
