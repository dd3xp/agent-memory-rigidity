"""Rescore a fixed submitted choice under the adjacent public scoring rule.

A diagnostic of two finite tables. Rescoring does not simulate another model
decision, a human response to feedback, or an unobserved search path.
"""
from collections import Counter
from itertools import product

from research.build_reuse import canonical
from . import pick52_design as d
from . import pick52_score as score


METRICS = ("old", "delivered", "optimal", "remote", "remote_optimal")


def kernel(g, index):
    width, changed, many = index
    spec = d.job(g, dict(width=width, changed=changed, many=many))
    old = tuple(d.encode(g, d.OLD)[k] for k in d.GROUPS)
    fees, near = score.graph(canonical(spec), old)
    if len(fees) != width:
        raise ValueError("Wrong feasible set")
    best = min(fees.values())
    return {choice: dict(old=int(choice == old), delivered=1,
                         optimal=int(fee == best), remote=int(choice not in near),
                         remote_optimal=int(choice not in near and fee == best))
            for choice, fee in fees.items()}


def split(left, right, a, b):
    """Return integer numerators, with a common divisor of two for components."""
    values = {}
    for name in METRICS:
        aa, ab, ba, bb = (table.get(x, {}).get(name, 0)
                          for table, x in ((left, a), (right, a), (left, b), (right, b)))
        change = bb-aa
        rule = (ab-aa)+(bb-ba)
        move = (ba-aa)+(bb-ab)
        if rule + move != 2*change:
            raise ValueError("Decomposition failed")
        values[name] = Counter(observed=change, rule_twice=rule, choice_twice=move)
    return values


def contrasts():
    for changed, many in product((False, True), repeat=2):
        for i, j in zip(d.WIDTHS[1:], d.WIDTHS[2:]):
            yield "width", (i, changed, many), (j, changed, many)
    for changed, w in product((False, True), d.WIDTHS):
        yield "placement", (w, changed, False), (w, changed, True)


def check(axis, left, right):
    if axis == "width":
        if not left.keys() < right.keys() or any(right[k] != v for k, v in left.items()):
            raise ValueError("Widths do not preserve points and labels")
    elif axis == "placement":
        if left.keys() != right.keys() or any(
                left[k][m] != right[k][m] for k in left for m in ("old", "remote", "delivered")):
            raise ValueError("Price switch changed eligibility")
    else:
        raise ValueError("Unknown comparison")


def expand(plan, report):
    """Group private endpoints internally. Emit only counts across histories."""
    panels = score.panels(plan, report)
    if not panels:
        return []
    points = {}
    for r in report["rows"]:
        labels = r["outcome"]["choices"]
        key = r["owner"], (r["width"], r["changed"], r["many"]), r["arm"]
        points[key] = tuple(labels[n] for n in d.GROUPS) if labels else None
    admitted = [g for g, e in zip(plan["schedule"], report["enrollment"], strict=True) if e["admitted"]]
    tables = {(g["owner"], i): kernel(g, i) for g in admitted for i in d.CELLS}
    output = []
    for axis, i, j in contrasts():
        totals = {arm: {key: Counter() for key in METRICS} for arm in score.ARMS}
        for g, panel in zip(admitted, panels, strict=True):
            h = g["owner"]
            left, right = tables[h, i], tables[h, j]
            check(axis, left, right)
            for arm in score.ARMS:
                difference = split(left, right, points[h, i, arm], points[h, j, arm])
                for name, numbers in difference.items():
                    if (numbers["observed"] != panel[j][arm][name]-panel[i][arm][name]
                            or axis == "width" and numbers["rule_twice"] < 0
                            or name == "old" and numbers["rule_twice"]):
                        raise ValueError("Endpoint drift")
                    totals[arm][name].update(numbers)
        output.append(dict(axis=axis, start=i, end=j, count=len(panels), totals=totals))
    return output
