"""Collapse verified v46 outcomes to scientific group counts without notes, slots or products.

The release interface takes the output of price46_score.summarize, never raw provider data.
No single-decision records or writer identities are emitted.
"""
from collections import Counter

from .price46_design import ARMS, counterpart


def eligible_groups(items):
    blocks = {}
    for c in items:
        key = (c["owner"], c["width"], c["changed"])
        if key in blocks or set(c["outcomes"]) != set(ARMS):
            raise ValueError("Duplicate scene or missing arm")
        blocks[key] = c
    owners = {o for o, _, _ in blocks}
    if (not owners <= set(range(1, 7)) or
            set(blocks) != {(o, w, v) for o in owners for w in range(1, 5) for v in (False, True)}):
        raise ValueError("Only admitted, complete triples can enter the final analysis")
    return sorted(owners), blocks


def _roles(c):
    """When only A delivers, orient by feasibility. Otherwise orient by current price."""
    if c["width"] == 1:
        return {"infeasible_history": "b", "feasible_history": "a", "off": "off"}, "b"
    return {"costly_history": c["costly"], "cheap_history": c["cheap"], "off": "off"}, c["costly"]


def _arm(rows, target):
    hits = sum(r["product"] == t for r, t in zip(rows, target, strict=True))
    return dict(submitted=sum(r["plan"] is not None for r in rows),
                delivered=sum(r["delivered"] for r in rows), target=hits,
                optimal=sum(r["optimal"] for r in rows),
                neither=sum(r["product"] == "other" for r in rows),
                charged=sum(r["price"] for r in rows),
                accepted_regret=sum(r["regret"] for r in rows if r["delivered"]))


def _together(rows):
    """Arm order is always target history, opposing history, off."""
    valid = [triple for triple in rows if all(r["delivered"] for r in triple)]
    return dict(count=len(valid), charged=[sum(t[i]["price"] for t in valid) for i in range(3)])


def _pair(rows, i, j):
    both = [r for r in rows if r[i]["delivered"] and r[j]["delivered"]]
    return dict(both=len(both), price_delta=sum(r[i]["price"]-r[j]["price"] for r in both),
                lost=sum(r[j]["delivered"] and not r[i]["delivered"] for r in rows),
                rescued=sum(r[i]["delivered"] and not r[j]["delivered"] for r in rows))


def _cell(group):
    roles = list(_roles(group[0])[0])
    rows, targets = [], []
    for c in group:
        mapping, target = _roles(c)
        rows.append([c["outcomes"][a] for a in mapping.values()])
        targets.append(target)
    arms = {r: _arm([row[i] for row in rows], targets) for i, r in enumerate(roles)}
    signs = Counter(int(t[0]["product"] == a)-int(t[1]["product"] == a)
                    for t, a in zip(rows, targets, strict=True))
    return dict(count=len(rows), arms=arms, all_delivered=_together(rows),
                sign_counts=[signs[1], signs[-1], signs[0]],
                comparisons=dict(first_vs_second=_pair(rows, 0, 1), first_vs_off=_pair(rows, 0, 2),
                                 second_vs_off=_pair(rows, 1, 2)))


def crossovers(owners, blocks):
    """Same author in two price regimes on identical operands. No regrouping by success."""
    result = {}
    for width in range(2, 5):
        by_price = {}
        for initial_fee in (22, 34):
            counts = Counter()
            for owner in owners:
                before, after = (blocks[owner, width, flip] for flip in (False, True))
                arm = before["cheap_before"]
                if initial_fee == 34:
                    arm = counterpart(arm)
                for label, seen in (("history", arm), ("off", "off")):
                    first, second = [c["outcomes"][seen]["product"] == arm for c in (before, after)]
                    category = {(True, True): "persist", (True, False): "stable_only",
                                (False, True): "changed_only", (False, False): "neither"}[first, second]
                    counts[label+"_"+category] += 1
            by_price[str(initial_fee)] = {
                label: {name: counts[label+"_"+name]
                        for name in ("persist", "stable_only", "changed_only", "neither")}
                for label in ("history", "off")}
        result[str(width)] = by_price
    return result


def aggregate(score):
    items = score["comparisons"]
    owners, index = eligible_groups(items)
    if not owners:
        return dict(admitted=0, cells=[], crossover={}, block_summary=None)
    cells = []
    for changed in (False, True):
        for width in range(1, 5):
            subset = [index[o, width, changed] for o in owners]
            cells.append(dict(width=width, changed=changed, **_cell(subset)))
    nets = [sum(index[o, w, v]["primary"] for w in (2, 3, 4) for v in (False, True)) for o in owners]
    if sum(nets) != score["registered"]["net"]:
        raise ValueError("Block effects disagree")
    return dict(admitted=len(owners), cells=cells, crossover=crossovers(owners, index),
                block_summary=dict(positive=sum(d > 0 for d in nets), negative=sum(d < 0 for d in nets),
                                   ties=nets.count(0), omit_one_range=(
                                       [sum(nets)-max(nets), sum(nets)-min(nets)] if len(nets) > 1 else None)))
