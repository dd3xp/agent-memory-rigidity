"""Offline candidate contrast for a single category change on an intact memory.

Each cell is a verified environment action or None for unknown delivery to the
reader. No material, prompt, history identifier or individual row is exported.
"""
from collections import Counter
from dataclasses import dataclass
from itertools import product

from . import openness47_design as layout
from .awm64_design import replica
from .openness47_score import verify
from .rollup43_score import exact
from .rollup_material_scope import LABELS
from .rollup_workflow_tag import MATERIALS

PRICES = {"stable": False, "changed": True}
CELLS = tuple(product(PRICES, MATERIALS, LABELS))
PAIRS = (("method", "record"), ("method", "neutral"), ("neutral", "record"))
STATES = ("old", "other", "rejected", "absent", "unknown")


@dataclass(frozen=True)
class Decision:
    state: str
    cost: int | None

    @property
    def old(self):
        if self.state in ("old", "other"):
            return int(self.state == "old")
        return None


def _decision(group, job, changed, action):
    if action is None:
        return Decision("unknown", None)
    verified = verify(action, job)
    if not verified["delivered"]:
        return Decision("absent" if verified["absent"] else "rejected", verified["price"])
    prior = action["plan"] == layout.display(layout.A, group["names"])
    alternative = action["plan"] == layout.display(layout.B, group["names"])
    if prior == alternative or verified["price"] != (34 if prior == changed else 22):
        raise ValueError("Wrong plan or tariff")
    return Decision("old" if prior else "other", verified["price"])


def _read(group, panel, price):
    if set(panel) != set(CELLS):
        raise ValueError("Keep a place for every assigned decision")
    changed = PRICES[price]
    job = layout.task(group, item=dict(width=2, changed=changed))
    return {(a, label): _decision(group, job, changed, panel[price, a, label])
            for a, label in product(MATERIALS, LABELS)}


def _marginal(items):
    counts = Counter(x.state for x in items)
    return dict(counts={s: counts[s] for s in STATES},
                delivered_cost=sum(x.cost for x in items if x.old is not None),
                rejected_cost=sum(x.cost for x in items if x.state == "rejected"))


def _delta(left, right):
    if left.old is None or right.old is None:
        return None
    return left.old - right.old


def _pair(rows, left, right, changed):
    pairs = [(r[left], r[right]) for r in rows]
    table = Counter((x.state, y.state) for x, y in pairs)
    joint = [(x, y) for x, y in pairs if _delta(x, y) is not None]
    net = sum(x.cost-y.cost for x, y in joint)
    old_gain, old_loss = table["old", "other"], table["other", "old"]
    if net != (old_gain-old_loss) * (12 if changed else -12):
        raise ValueError("Counterfactual bill mismatch")
    return dict(joint=len(joint), left_only_old=old_gain, right_only_old=old_loss,
                left_extra_cost=net if joint else None,
                transitions={s: {t: table[s, t] for t in STATES} for s in STATES})


def _slope(row, arm):
    return _delta(row[arm, "method"], row[arm, "record"])


def _worst_p(bounds):
    """Consider every attainable sign pattern from all binary completions."""
    possibilities = {(0, 0)}
    for lo, hi in bounds:
        signs = {((v > 0), (v < 0)) for v in range(lo, hi+1)}
        possibilities = {(p+a, n+b) for p, n in possibilities for a, b in signs}
    return max(exact([1]*p+[-1]*n)["two_sided_p"] if p+n else 1
               for p, n in possibilities)


def _interaction(rows, arm, test):
    """Difference of paired category effects, always on the SAME four deliveries."""
    values, bounds = [], []
    for row in rows:
        coeff = ((arm, "method", 1), (arm, "record", -1),
                 ("facts", "method", -1), ("facts", "record", 1))
        terms = [(row[a, label].old, c) for a, label, c in coeff]
        bounds.append(tuple(sum(c*x if x is not None else side(0, c) for x, c in terms)
                            for side in (min, max)))
        if all(x is not None for x, _ in terms):
            values.append(_slope(row, arm) - _slope(row, "facts"))
    signs = [(v > 0)-(v < 0) for v in values]
    reference = exact(signs)
    p = reference["two_sided_p"] if test and any(signs) else None
    worst = min(1, 2*_worst_p(bounds)) if test else None
    return dict(four_delivered=len(values), counts={str(i): values.count(i) for i in range(-2, 3)},
                total=sum(values) if values else None,
                old_count_bounds=[sum(r) for r in zip(*bounds, strict=True)], worst_adjusted=worst,
                sign_reference=p, adjusted=min(1, 2*p) if p is not None else None)


def _at_price(rows, price, complete):
    changed = PRICES[price]
    arms = {}
    for arm in MATERIALS:
        labels = {label: _marginal([row[arm, label] for row in rows]) for label in LABELS}
        pairs = {f"{l}_minus_{r}": _pair(rows, (arm, l), (arm, r), changed) for l, r in PAIRS}
        arms[arm] = dict(labels=labels, pairs=pairs)
    # A rescue and an induction can happen on the same or disjoint histories.
    joint = Counter((_delta(row["procedure", "neutral"], row["procedure", "record"]),
                     _delta(row["awm_rule", "method"], row["awm_rule", "neutral"])) for row in rows)
    vals = (1, 0, -1, None)
    return dict(arms=arms,
                procedure_minus_rule={l: _pair(rows, ("procedure", l), ("awm_rule", l), changed)
                                      for l in LABELS},
                vs_facts={a: _interaction(rows, a, changed and complete) for a in ("procedure", "awm_rule")},
                neutral_directions={str(i): {str(j): joint[i, j] for j in vals} for i in vals})


def evaluate(panels):
    """Integer keys address the original public schedule, zero based. No sampling."""
    schedule = replica()["schedule"]
    if (len(schedule) != 32 or set(panels) != set(range(32))
            or any(type(i) is not int for i in panels)):
        raise ValueError("Expected the entire roster of 32 histories")
    data = {p: [_read(g, panels[i], p) for i, g in enumerate(schedule)] for p in PRICES}
    flags = (1, 0, -1, None)
    together = {}
    for arm in MATERIALS:
        grid = Counter((_slope(a, arm), _slope(b, arm))
                       for a, b in zip(data["stable"], data["changed"], strict=True))
        together[arm] = {str(i): {str(j): grid[i, j] for j in flags} for i in flags}
    assigned = len(schedule)*len(CELLS)
    observed = sum(v.state != "unknown" for group in data.values()
                   for row in group for v in row.values())
    return dict(assigned=assigned, histories=len(schedule), observed=observed,
                by_price={p: _at_price(rows, p, assigned == observed) for p, rows in data.items()},
                stable_by_changed=together)
