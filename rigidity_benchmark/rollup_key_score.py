"""History-level v66 tests and anonymous accounting of accepted and rejected plans."""

from collections import Counter
from dataclasses import dataclass
from math import comb

from research.build_reuse import canonical
from .openness47_design import A, B
from .openness47_score import verify
from .price44_request import execute_plan
from .rollup43_design import display
from .rollup_cues import CELLS
from .rollup_key_design import ARMS, order
from .rollup_output_keys import translate
from .schedule_offers import require


COMPARISONS = (("procedure", "facts"), ("procedure", "awm_rule"), ("awm_rule", "facts"))
FEATURES = ("name", "key", "name_minus_key")
AXES = ("price", "name", "key")
CATEGORIES = ("neither", "key_only", "name_only", "both")


@dataclass(frozen=True)
class Choice:
    role: int
    cost: int
    raw: str | None
    omitted_translation_matches: bool
    translation_needed: bool


def apply(job, raw, status):
    """Use only the submitted fields and the current key mapping to execute."""
    require((raw is None and status in ("blocked", "invalid", "output_limit"))
            or (raw is not None and status == "submitted"))
    bits = translate(job, raw, to_keys=False) if raw is not None else None
    return dict(raw=raw, action=execute_plan(job, bits, status))


def observe(group, cell, job, result):
    raw, action = result["raw"], result["action"]
    require(canonical(apply(job, raw, action["status"])) == canonical(result))
    verify(action, job)
    # Derive the role directly from the paid bill, then check both alphabet maps.
    p, n, k = (1-2*t for t in cell)
    role = (28-action["cost"])*p//6 if action["delivered"] else 0
    prior, other = (display(bits, group["names"]) for bits in (A, B))
    require(role in (-1, 0, 1) and action["delivered"] == bool(role))
    if role:
        require(action["cost"] == 28-6*role*p)
        require((raw == prior) == (k == role))
        require(action["plan"] == (prior if n == role else other))
    else:
        require(raw != prior)
    cheap_name = prior if n == p else other
    # The spare key moves. The non-prior stream triple need not be a valid key triple.
    cheap_key = translate(job, cheap_name, to_keys=True)
    return Choice(role, action["cost"], raw, raw == cheap_name, cheap_name != cheap_key)


def _gate(values, complete, uncertainty):
    require(len(values) == 32)
    pos, neg = sum(v > 0 for v in values), sum(v < 0 for v in values)
    n = pos+neg
    total = sum(values)
    tail = sum(comb(n, i) for i in range(min(pos, neg)+1))
    adjusted = min(1, 12*tail / 2**n) if n else None
    passed = bool(n and adjusted <= 0.05 and (pos-neg)*total > 0)
    aligned = bool(complete and sum(complete)*total > 0)
    direction = (1 if total > 0 else -1) if passed and aligned else 0
    return dict(positive=pos, negative=neg, tied=32-n, adjusted_p=adjusted,
                mean=total/256, sign_passed=passed, direction=direction,
                complete_histories=len(complete),
                complete_mean=sum(complete)/(8*len(complete)) if complete else None,
                sensitivity=[(total-uncertainty)/256, (total+uncertainty)/256])


def _terms(a, b, feature):
    value = radius = 0
    for c in CELLS:
        _, i, j = c
        weight = {"name": 1-2*i, "key": 1-2*j, "name_minus_key": 2*(j-i)}[feature]
        value += (a[c].role-b[c].role)*weight
        radius += abs(weight)*((a[c].role == 0)+(b[c].role == 0))
    return value, radius


def _bills(pairs):
    cells = {}
    for c in CELLS:
        p, i, j = c
        name = CATEGORIES[2*int(i != p)+int(j != p)]
        price = "repriced" if p else "original"
        joined = [(a[c].cost, b[c].cost) for a, b in pairs if a[c].role and b[c].role]
        n = len(joined)
        higher = sum(x > y for x, y in joined)
        lower = sum(x < y for x, y in joined)
        delta = sum(x-y for x, y in joined)
        require(delta == 12*(higher-lower))
        cells.setdefault(name, {})[price] = dict(joint=n, higher=higher, lower=lower,
                                                 same=n-higher-lower, net=delta if n else None)
    require(len(cells) == 4 and all(len(x) == 2 for x in cells.values()))
    return cells


def _edge(pairs, axis, price=None):
    moves = Counter(joint=0, incomplete=0)
    for side in ('focus', 'reference'):
        for event in ('changed_fields', 'a_to_b', 'b_to_a', 'same_role'):
            moves[side+'_'+event] = 0
    for a, b in pairs:
        for c in CELLS:
            if c[axis] or (price is not None and c[0] != price):
                continue
            other = list(c)
            other[axis] = 1 if axis else True
            d = tuple(other)
            if not all(group[x].role for group in (a, b) for x in (c, d)):
                moves["incomplete"] += 1
                continue
            moves["joint"] += 1
            for group, side in ((a, "focus"), (b, "reference")):
                x, y = group[c], group[d]
                if x.raw != y.raw:
                    moves[side+"_changed_fields"] += 1
                if x.role != y.role:
                    moves[side+("_a_to_b" if x.role == 1 else "_b_to_a")] += 1
                else:
                    moves[side+"_same_role"] += 1
    require(moves["joint"]+moves["incomplete"] == (128 if price is None else 64))
    return dict(moves)


def _compare(pairs, primary):
    gates = {}
    if primary:
        for feature in FEATURES:
            values, widths = zip(*(_terms(a, b, feature) for a, b in pairs), strict=True)
            full = [v for v, (a, b) in zip(values, pairs, strict=True)
                    if all(a[c].role and b[c].role for c in CELLS)]
            gates[feature] = _gate(values, full, sum(widths))
    by_price = {p: {k: _edge(pairs, j, flag) for j, k in enumerate(AXES) if j}
                for p, flag in (("original", False), ("repriced", True))}
    return dict(tests=gates, bills=_bills(pairs), edges_by_price=by_price,
                edges={k: _edge(pairs, j) for j, k in enumerate(AXES)})


def _census(choices):
    totals = Counter(matches_untranslated_charges=0)
    for kind in ('cheap', 'costly', 'not_submitted', 'rejected'):
        totals[kind] = totals[kind+'_charges'] = 0
        if kind != 'not_submitted':
            totals['matches_untranslated_'+kind] = 0
    for x in choices:
        price = "cheap" if x.cost == 22 else "costly"
        state = price if x.role else "not_submitted" if x.raw is None else "rejected"
        totals[state] += 1
        totals[state+"_charges"] += x.cost
        if x.omitted_translation_matches:
            totals["matches_untranslated_"+state] += 1
            totals["matches_untranslated_charges"] += x.cost
    return dict(totals)


def _summary(chain):
    data = {}
    for flag, label in ((False, "original"), (True, "repriced")):
        observations = [a[c] for a in chain for c in CELLS if c[0] == flag]
        data[label] = dict(all=_census(observations))
        for needed, key in ((True, "different"), (False, "coincident")):
            cells = [x for x in observations if x.translation_needed == needed]
            require(len(cells) == (96 if needed else 32))
            data[label][key] = _census(cells)
    return data


def _conclusion(comparisons):
    tested = [comparisons["procedure_vs_"+k] for k in ("facts", "awm_rule")]
    for axis, direction in (("name", 1), ("key", -1)):
        if all(row["tests"][axis]["direction"] == 1 and
               row["tests"]["name_minus_key"]["direction"] == direction for row in tested):
            def net(bills):
                return sum(x["net"] for p in bills.values() for x in p.values() if x["joint"])
            category = axis+"_only"
            costly = all(net(r["bills"]) > 0 and net({category: r["bills"][category]}) > 0 for r in tested)
            return dict(leading=axis, accompanied_by_excess_cost=costly)
    return dict(leading=None, accompanied_by_excess_cost=None)


def aggregate(groups, seed, panels):
    """Only complete, authenticated panels can be passed to this function."""
    owners = set(range(1, 33))
    require(len(groups) == 32 and set(panels) == {g["owner"] for g in groups} == owners)
    readings = []
    for g in groups:
        data = panels[g["owner"]]
        require(set(data) == set(ARMS))
        jobs = {cell: order(g, seed, cell) for cell in CELLS}
        for observations in data.values():
            require({canonical(list(c)) for c in observations} == {canonical(list(c)) for c in CELLS})
        readings.append({arm: {c: observe(g, c, jobs[c], data[arm][c]) for c in CELLS} for arm in ARMS})
    comparisons = {a+"_vs_"+b: _compare([(r[a], r[b]) for r in readings], a == "procedure")
                   for a, b in COMPARISONS}
    return dict(assigned=768, histories=32, observed=768,
                conditions={arm: _summary([r[arm] for r in readings]) for arm in ARMS},
                comparisons=comparisons, conclusion=_conclusion(comparisons))
