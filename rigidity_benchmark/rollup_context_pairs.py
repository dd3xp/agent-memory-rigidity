"""v68. Two prespecified interactions and their bills on the same four deliveries."""
from collections import Counter
from itertools import product

from .awm64_design import replica
from .openness47_design import task
from .rollup_context_design import CELLS, LAYOUTS, MATERIALS, PRICES
from .rollup_scope_pairs import _decision, _delta, _interaction, _marginal, _pair


TESTS = ("compact", "early")
MOVES = (("compact", "near"), ("early", "near"), ("compact", "early"))
CONTRASTS = (("procedure", "awm_rule"), ("procedure", "facts"), ("awm_rule", "facts"))


def _gap(rows, start, changed, test):
    # The common sign-test primitive takes two columns and a reference arm.
    # Map to (start - near) for procedure minus the same for demonstration.
    keys = {(a, t): (arm, tag) for a, arm in (("procedure", "procedure"), ("facts", "awm_rule"))
            for t, tag in (("method", start), ("record", "near"))}
    projected = [{k: row[source] for k, source in keys.items()} for row in rows]
    effect = _interaction(projected, "procedure", test)
    both = [row for row in rows if all(row[q].old is not None for q in keys.values())]
    bills = {}
    for arm in ("procedure", "awm_rule"):
        # Positive: higher cost BEFORE moving / adding the copy.
        bills[arm] = _pair(both, (arm, start), (arm, "near"), changed)
    n = len(both)
    if n != effect["four_delivered"]:
        raise ValueError("Bad intersection")
    if n:
        saving = bills["procedure"]["left_extra_cost"]
        control = bills["awm_rule"]["left_extra_cost"]
        if saving-control != effect["total"]*(12 if changed else -12):
            raise ValueError("Inconsistent paired cost difference")
    return dict(effect=effect, on_four=bills)


def _compare(rows, changed, test):
    groups = {}
    for a in MATERIALS:
        cells = {k: _marginal([r[a, k] for r in rows]) for k in LAYOUTS}
        moves = {l+"_minus_"+r: _pair(rows, (a, l), (a, r), changed) for l, r in MOVES}
        groups[a] = dict(layouts=cells, moves=moves)
    contrasts = {k: {a+"_minus_"+b: _pair(rows, (a, k), (b, k), changed)
                     for a, b in CONTRASTS} for k in LAYOUTS}
    return dict(arms=groups, contrasts=contrasts,
                gaps={s: _gap(rows, s, changed, test) for s in TESTS})


def _across(data, arm, start):
    # +1 means the nearby copy favors the old solution.
    def delta(row):
        return _delta(row[arm, "near"], row[arm, start])
    pairs = Counter((delta(s), delta(c)) for s, c in
                    zip(data["stable"], data["changed"], strict=True))
    keys = (1, 0, -1, None)
    return {str(i): {str(j): pairs[i, j] for j in keys} for i in keys}


def evaluate(panels):
    if set(panels) != set(range(32)) or any(type(i) is not int for i in panels):
        raise ValueError("32 original practice histories required")
    data = {price: [] for price in PRICES}
    for i, group in enumerate(replica()["schedule"]):
        panel = panels[i]
        if set(panel) != set(CELLS):
            raise ValueError("All three layouts required")
        for price, changed in PRICES.items():
            job = task(group, item=dict(width=2, changed=changed))
            data[price].append({(a, k): _decision(group, job, changed, panel[price, a, k])
                                for a, k in product(MATERIALS, LAYOUTS)})
    observed = sum(d.state != "unknown" for group in data.values() for row in group for d in row.values())
    prices = {p: _compare(data[p], changed, changed and observed == 576) for p, changed in PRICES.items()}
    cross = {a: {s: _across(data, a, s) for s in TESTS} for a in MATERIALS}
    return dict(assigned=576, histories=32, observed=observed, by_price=prices, stable_by_changed=cross)
