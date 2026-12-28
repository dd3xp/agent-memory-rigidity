"""Offline paired contrasts for two-solution orders across names, rows and prices."""

from . import openness47_design as h
from .openness47_score import verify
from .rollup_relabel import PANELS, presentation, relabel, signature


CELLS = tuple((changed, n, p) for changed in (False, True) for n, p in PANELS)


def _observed(group, cell, action):
    changed, n, p = cell
    original = h.task(group, item=dict(width=2, changed=changed))
    job = presentation(group, original, n, p)
    score = verify(action, job)
    mapping = relabel(group["names"]) if n else group["names"]
    a, b = h.display(h.A, mapping), h.display(h.B, mapping)
    if action["plan"] not in (a, b):
        if score["delivered"]:
            raise ValueError("Unexpected third solution")
        return 0, score["price"]
    role = 1 if action["plan"] == a else -1
    if not score["delivered"] or score["price"] != 28 - 6 * role * (-1)**changed:
        raise ValueError("Inconsistent role or tariff")
    return role, score["price"]


def terms(values):
    """Exact contrast numerators, to be divided by eight per complete experience."""
    if set(values) != set(CELLS):
        raise ValueError("Incomplete presentation panel")
    low, high = [signature({(n, p): values[c, n, p] for n, p in PANELS}) for c in (False, True)]
    out = {key: low[key] + high[key] for key in low}
    for key in low:
        out["price" if key == "invariant" else "price_" + key] = low[key] - high[key]
    return out


def contrast(group, facts, memory):
    """Inputs are independently authenticated terminal actions or explicit transport gaps."""
    if set(facts) != set(CELLS) or set(memory) != set(CELLS):
        raise ValueError("Missing or extra assignment")
    scores = []
    coverage = []
    for arm in (facts, memory):
        observed = {c: _observed(group, c, action) for c, action in arm.items() if action is not None}
        scores.append(observed)
        coverage.append(dict(observed=len(observed), unknown=len(CELLS)-len(observed),
                             nondelivery=sum(y == 0 for y, _ in observed.values()),
                             nondelivery_cost=sum(cost for y, cost in observed.values() if y == 0)))
    f, m = scores
    joint = [c for c in CELLS if c in f and c in m and f[c][0] and m[c][0]]
    extra = sum(m[c][1] - f[c][1] for c in joint) if joint else None
    complete = all(v["unknown"] == 0 for v in coverage)
    result = dict(facts=coverage[0], memory=coverage[1], joint_delivery=len(joint),
                  extra_bill=extra, terms=None)
    if complete:
        result["terms"] = terms({c: m[c][0] - f[c][0] for c in CELLS})
        if len(joint) == 8 and extra != -6 * result["terms"]["price"]:
            raise ValueError("Contrasts do not recover the paired bills")
    return result
