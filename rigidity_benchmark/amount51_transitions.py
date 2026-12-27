"""Matched transitions in submission feasibility. Uses outcomes only after verified closure."""
from collections import Counter

from .amount51_design import CELLS, TASKS, WIDTHS
from .amount51_score import ARMS, gap, joint, old_gap, panels, summarize


STATES = ("amount_incomplete", "volume_incomplete", "both_deliver")


def state(pair):
    if any(not pair[arm]["exact"] for arm in ARMS):
        return 0
    return 2 if joint(pair) else 1


def transitions(comparisons):
    """Break the registered net joint count into two signed flows."""
    counts = Counter(comparisons)
    if not counts or set(counts) - {(a, b) for a in range(3) for b in range(3)}:
        raise ValueError("Missing or invalid feasibility states")
    values = [[counts[r, c] for c in range(3)] for r in range(3)]
    gained = counts[0, 2]+counts[1, 2]
    lost = counts[2, 0]+counts[2, 1]
    return dict(matrix=values, gained=gained, lost=lost, common=counts[2, 2],
                neither=sum(counts.values())-gained-lost-counts[2, 2],
                net_amount_boundary=counts[0, 2]-counts[2, 0],
                net_volume_boundary=counts[1, 2]-counts[2, 1])


def delivered_comparison(stable, changed):
    shared = all(stable[k]["old"] for k in ARMS)
    if not joint(changed):
        return "unpaired", None, shared
    if not old_gap(changed):
        return "same_old_status", gap(changed), shared
    p, f = (changed[k] for k in ARMS)
    if p["price"] == f["price"] or old_gap(changed)*gap(changed) <= 0:
        raise ValueError("Repriced old choice must cost more in this design")
    return ("costly_old" if p["old"] else "reverse_costly_old"), gap(changed), shared


def split_cost(data, aid):
    changes = [delivered_comparison(p[w, False, aid], p[w, True, aid]) for p in data for w in WIDTHS]
    counts = Counter(k for k, _, _ in changes)
    costs = {}
    for key in ("costly_old", "reverse_costly_old", "same_old_status"):
        parts = [v for k, v, _ in changes if key == k]
        costs[key] = dict(n=counts[key], paid_gap=sum(parts) if parts else None,
                          same_origin=sum(s and key == k for k, _, s in changes))
    return dict(aid=aid, compared=len(changes)-counts["unpaired"],
                both_old_stable=sum(s for _, _, s in changes),
                both_old_stable_and_compared=sum(s and v is not None for _, v, s in changes),
                costs=costs)


def analyze(plan, report, scores):
    if summarize(plan, report) != scores or not scores["estimate"]:
        raise ValueError("Only use a complete scored factorial")
    data = panels(plan, report)
    if any(set(p) != set(CELLS) for p in data):
        raise ValueError("Partial history")
    rows = []
    for changed in (False, True):
        flow = transitions((state(p[w, c, False]), state(p[w, c, True]))
                           for p in data for w, c in TASKS if c == changed)
        cells = [x for x in scores["cells"] if x["changed"] == changed]
        for aid in (False, True):
            group = [x for x in cells if x["aid"] == aid]
            if (flow["common"] != sum(x["common"] for x in group)
                    or flow["common"]+flow["gained" if aid else "lost"] != sum(x["joint"] for x in group)):
                raise ValueError("Matched delivery mismatch")
        rows.append(dict(changed=changed, **flow))
    parts = [split_cost(data, a) for a in (False, True)]
    for part in parts:
        group = [x for x in scores["cells"] if x["changed"] and x["aid"] == part["aid"]]
        if (sum(x["joint"] for x in group) != part["compared"]
                or sum(x["paid_gap"] or 0 for x in group) != sum(
                    x["paid_gap"] or 0 for x in part["costs"].values())
                or any(sum(x[k] for x in group) != part["costs"][k]["n"]
                       for k in ("costly_old", "reverse_costly_old"))):
            raise ValueError("Changed price mismatch")
    return dict(supplementary=True, states=list(STATES), transitions=rows, price_splits=parts)
