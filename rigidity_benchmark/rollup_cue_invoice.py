"""v65 independent tabulation for a closed, authenticated set of actions.

Recover each delivered role from the amount paid. Do not use the primary
scorer, its plan-to-role lookup, its contrast functions or its decision rule.
"""

from collections import Counter
from itertools import product

from . import openness47_design as design
from .openness47_score import verify
from .rollup_relabel import presentation
from .schedule_offers import require


ARMS = ("facts", "procedure", "awm_rule")
PAIRS = (("procedure", "facts"), ("procedure", "awm_rule"), ("awm_rule", "facts"))
PRICES = ("original", "repriced")
AXES = ("price", "name", "position")
GATES = ("name", "name_minus_position")
CATEGORIES = ("neither_costly", "row_costly", "letter_costly", "both_costly")
STATES = ("higher", "lower", "same", "nondelivery", "unknown")
MOVES = ("aligned", "opposite", "fixed_a", "fixed_b")
GRID = tuple(product((False, True), (0, 1), (0, 1)))
# Three binary digits in price, name, row order. The mask selects the factors
# multiplied in a contrast. Toggling one digit also gives the adjacent order.
TERMS = ("invariant", "position", "name", "interaction",
         "price", "price_position", "price_name", "price_interaction")
SIGNS = tuple(tuple(1-2*((i & k).bit_count() % 2) for i in range(8)) for k in range(8))


def _read(group, panel):
    require(set(panel) == set(ARMS) and all(set(panel[a]) == set(GRID) for a in ARMS))
    record = {a: [] for a in ARMS}
    for changed, name, row in GRID:
        spec = design.task(group, item=dict(width=2, changed=changed))
        job = presentation(group, spec, name, row)
        for arm in ARMS:
            action = panel[arm][changed, name, row]
            if action is None:
                raise ValueError("Unobserved action: use the interrupted ledger, not the full release")
            score = verify(action, job)
            price = score["price"]
            role = 0
            if score["delivered"]:
                require(price in (22, 34))
                role = 1 if price == (34 if changed else 22) else -1
            record[arm].append((role, price))
    return record


def _arm(rows):
    patterns = Counter()
    for row in rows:
        values = tuple(v for v, _ in row)
        exact = {SIGNS[4]: "cheap", SIGNS[2]: "letters", SIGNS[1]: "rows", SIGNS[0]: "old_role"}
        patterns["nondelivery" if 0 in values else exact.get(values, "mixed")] += 1
    out = {}
    for i, label in enumerate(PRICES):
        group = [a for row in rows for a in row[4*i:4*i+4]]
        out[label] = dict(delivered=sum(bool(y) for y, _ in group),
                          expensive=sum(y != 0 and b == 34 for y, b in group),
                          nondelivery_cost=sum(b for y, b in group if not y))
    return out, dict(patterns)


def _terms(a, b):
    delta = [x[0]-y[0] for x, y in zip(a, b, strict=True)]
    values = {k: sum(d*s for d, s in zip(delta, signs, strict=True))
              for k, signs in zip(TERMS, SIGNS, strict=True)}
    values["name_minus_position"] = values["name"] - values["position"]
    return values


def _effects(group, complete, primary):
    values = [_terms(a, b) for a, b in group]

    def sums(rows):
        return {k: dict(sum_numerators=sum(row[k] for row in rows)) for k in rows[0]} if rows else {}

    tests = {k: dict(positive=sum(r[k] > 0 for r in values), negative=sum(r[k] < 0 for r in values))
             for k in GATES} if primary else {}
    return dict(eight_joint=len(complete), terms=sums(values), tests=tests,
                all_delivered_terms=sums([_terms(a, b) for a, b in complete]))


def _directions(group):
    # Same eight-slot numerator, restricted to route differences where the two
    # answers both delivered. No comparable cell is distinct from a net tie.
    def rank(value):
        return 0 if value > 0 else 1 if value == 0 else 2

    tables = {key: [[0]*4 for _ in range(3)] for key in GATES}
    for a, b in group:
        raw = _terms(a, b)
        for key in GATES:
            matched = []
            for (x, _), (y, _), (_, n, r) in zip(a, b, GRID, strict=True):
                weight = (1-2*n) if key == "name" else 2*(r-n)
                if x and y and weight:
                    matched.append(weight*(x-y))
            column = rank(sum(matched)) if matched else 3
            tables[key][rank(raw[key])][column] += 1
    return tables


def _fees(group):
    # Compare mirror endpoints i and 7-i, complementing all three factors.
    grids = {k: [[0]*5 for _ in range(5)] for k in CATEGORIES}
    bills = {p: [0, 0] for p in PRICES}
    for a, b in group:
        outcomes = []
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            if not x[0] or not y[0]:
                outcomes.append(3)
                continue
            outcomes.append({12: 0, -12: 1, 0: 2}[x[1]-y[1]])
            bill = bills[PRICES[i//4]]
            bill[0] += x[1]
            bill[1] += y[1]
        for i, category in enumerate(CATEGORIES):
            grids[category][outcomes[i]][outcomes[7-i]] += 1
    return ({k: dict(original_by_repriced=v) for k, v in grids.items()},
            {k: dict(focus=x or None, reference=y or None) for k, (x, y) in bills.items()})


def _links(group, bit):
    # Count role pairs by their two endpoints instead of comparing scores.
    signs = {(1, -1): "aligned", (-1, 1): "opposite", (1, 1): "fixed_a", (-1, -1): "fixed_b"}
    sides = (Counter(), Counter())
    coflip = opposed = 0
    for a, b in group:
        for j in range(8):
            if j & bit:
                continue
            x, y = [(row[j][0], row[j | bit][0]) for row in (a, b)]
            if 0 in x or 0 in y:
                continue
            sides[0][signs[x]] += 1
            sides[1][signs[y]] += 1
            if x[0] != x[1] and y[0] != y[1]:
                coflip += 1
                opposed += x != y
    focus, ref = [{k: c[k] for k in MOVES} for c in sides]
    return dict(focus=focus, reference=ref, both_flip=coflip, opposite_flips=opposed)


def invoice_counts(groups, panels):
    """Build fixed-field aggregate counts only. No unpublished keys are copied."""
    require(len(groups) == len(panels) == 32)
    require(all(type(g["owner"]) is int for g in groups) and all(type(k) is int for k in panels))
    require({g["owner"] for g in groups} == set(panels) == set(range(1, 33)))
    rows = [_read(g, panels[g["owner"]]) for g in groups]
    arms, patterns, effects, mirrors, invoices, edges = {}, {}, {}, {}, {}, {}
    for arm in ARMS:
        arms[arm], patterns[arm] = _arm([r[arm] for r in rows])
    vote_support = {}
    for a, b in PAIRS:
        key = a+"_vs_"+b
        group = [(r[a], r[b]) for r in rows]
        complete = [(x, y) for x, y in group if all(v for v, _ in x+y)]
        effects[key] = _effects(group, complete, a == "procedure")
        if a == "procedure":
            vote_support[key] = _directions(group)
        mirrors[key], invoices[key] = _fees(group)
        edges[key] = dict(axes={axis: dict(observed=_links(group, bit), complete=_links(complete, bit))
                                for axis, bit in zip(AXES, (4, 2, 1), strict=True)})
    return dict(science=dict(arms=arms, exact_patterns=patterns, differences=effects),
                descriptive_mirrors=dict(comparisons=mirrors), edges=edges, matched_bills=invoices, vote_support=vote_support)
