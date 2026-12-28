"""Build and check an anonymous full-panel v65 release after cold verification."""

from fractions import Fraction
import json

from .rollup_cue_invoice import (
    ARMS, AXES, CATEGORIES, GATES, MOVES, PAIRS, PRICES, SIGNS, STATES, TERMS, invoice_counts,
)
from .schedule_offers import require


def _same(x, y):
    def encoded(v):
        return json.dumps(v, sort_keys=True, ensure_ascii=True, allow_nan=False)

    require(encoded(x) == encoded(y))


def _number(n, high, low=0):
    require(type(n) is int and low <= n <= high)
    return n


def _gate(t, value):
    pos = _number(t["positive"], 32)
    neg = _number(t["negative"], 32-pos)
    n = pos+neg
    require(pos-16*neg <= value <= 16*pos-neg)
    # Sum the fair-coin mass at both extremes by recurrence, including ties
    # only in the history denominator. The all-tied reference is undefined.
    mass = Fraction(1, 2**n)
    tail = mass
    for i in range(min(pos, neg)):
        mass = mass*(n-i)/(i+1)
        tail += mass
    p = min(1, 2*tail)
    passes = bool(n and value > 0 and pos > neg and 4*p <= Fraction(1, 20))
    return dict(histories=32, missing=0, positive=pos, negative=neg, tied=32-n,
                sum_numerators=value, divisor=256, average=value/256,
                two_sided_sign=float(p) if n else None,
                four_test_adjusted=min(1, float(4*p)) if n else None, available_positive=passes)


def _arm(data, raw_patterns):
    totals = {}
    for p in PRICES:
        d = data[p]
        n = _number(d["delivered"], 128)
        e = _number(d["expensive"], n)
        paid = _number(d["nondelivery_cost"], 49*(128-n))
        totals[p] = dict(observed=128, unknown=0, delivered=n, expensive=e, nondelivery=128-n,
                         delivered_cost=22*n+12*e if n else None, nondelivery_cost=paid)
    keys = ("old_role", "cheap", "letters", "rows", "mixed", "nondelivery")
    patterns = {k: _number(raw_patterns[k], 32, 1) for k in keys if k in raw_patterns}
    require(sum(patterns.values()) == 32)
    lost = patterns.get("nondelivery", 0)
    require(lost <= sum(v["nondelivery"] for v in totals.values()) <= 8*lost)
    split = 2*(patterns.get("letters", 0)+patterns.get("rows", 0))
    for k, row in totals.items():
        require(row["expensive"] >= split+4*patterns.get("old_role", 0)*(k == "repriced"))
        require(row["delivered"]-row["expensive"] >= split+4*patterns.get("cheap", 0)
                + 4*patterns.get("old_role", 0)*(k == "original"))
    return totals, patterns


def _mirror(t, complete):
    grid = t["original_by_repriced"]
    require(len(grid) == 5 and all(len(r) == 5 for r in grid))
    cells = [[_number(v, 32) for v in row] for row in grid]
    require(sum(map(sum, cells)) == 32 and not any(cells[4]) and not any(row[4] for row in cells))
    joint = sum(sum(r[:3]) for r in cells[:3])
    require(joint >= complete)
    return dict(histories=32, all_four_delivered=joint, higher_both=cells[0][0],
                lower_both=cells[1][1], original_by_repriced=cells)


def _charge(arm, n, amount):
    require(n <= arm["delivered"])
    if not n:
        require(amount is None)
        return 0
    extra = _number(amount, 34*n, 22*n)-22*n
    require(extra % 12 == 0)
    expensive = extra//12
    require(0 <= arm["expensive"]-expensive <= arm["delivered"]-n)
    return expensive


def _costs(pair, mirrors, invoices, focus, ref):
    # Marginalise opposite vertices back to the two original prices.
    grids = [m["original_by_repriced"] for m in mirrors.values()]
    high = low = total = 0
    for i, p in enumerate(PRICES):
        def marginal(grid, j):
            return sum(grid[j]) if i == 0 else sum(r[j] for r in grid)

        up, down, same = [sum(marginal(g, j) for g in grids) for j in range(3)]
        n = up+down+same
        require(n >= focus[p]["delivered"]+ref[p]["delivered"]-128)
        a = _charge(focus[p], n, invoices[p]["focus"])
        b = _charge(ref[p], n, invoices[p]["reference"])
        require(0 <= a-up == b-down <= same)
        pair[p+"_joint"] = n
        pair[p+"_net_expensive"] = up-down if n else None
        high += up
        low += down
        total += n
    full = pair["eight_joint"]
    require(8*full <= total <= 7*32+full)
    pair.update(higher=high, lower=low, joint_deliveries=total,
                bill_difference=12*(high-low) if total else None)


def _coefficients(raw, n):
    if not n:
        return {}
    terms = {k: dict(sum_numerators=_number(raw[k]["sum_numerators"], 16*n, -16*n), divisor=8*n)
             for k in TERMS+("name_minus_position",)}
    require(terms["name_minus_position"]["sum_numerators"] ==
            terms["name"]["sum_numerators"]-terms["position"]["sum_numerators"])
    return terms


def _effect(raw, focus, ref, primary):
    full = _number(raw["eight_joint"], 32)
    terms = _coefficients(raw["terms"], 32)
    joint = _coefficients(raw["all_delivered_terms"], full)
    # At either price the role aligned to the cheap answer scores +1, an
    # expensive delivery scores -1, and a known non-delivery scores zero.
    def signed(row):
        return row["delivered"]-2*row["expensive"]

    left, right = [signed(focus[k])-signed(ref[k]) for k in PRICES]
    require(terms["price"]["sum_numerators"] == left+right)
    require(terms["invariant"]["sum_numerators"] == left-right)
    for k, term in terms.items():
        both = joint[k]["sum_numerators"] if full else 0
        require(both % 2 == 0 and abs(term["sum_numerators"]-both) <= 16*(32-full))
    tests = {k: _gate(raw["tests"][k], terms[k]["sum_numerators"]) for k in GATES} if primary else {}
    return dict(assigned=32, observed=32, matched_observed=256, eight_joint=full,
                tests=tests, terms=terms, all_delivered_terms=joint)


def _side(raw, cap):
    out = {s: _number(raw[s], cap) for s in MOVES}
    return dict(**out, flips=out["aligned"]+out["opposite"], net=out["aligned"]-out["opposite"])


def _axis(raw, cap):
    a, b = [_side(raw[k], cap) for k in ("focus", "reference")]
    n = sum(a[k] for k in MOVES)
    require(n <= cap and n == sum(b[k] for k in MOVES))
    both = _number(raw["both_flip"], min(a["flips"], b["flips"]), max(0, a["flips"]+b["flips"]-n))
    opposed = _number(raw["opposite_flips"], both)
    require(opposed <= min(a["aligned"], b["opposite"])+min(b["aligned"], a["opposite"]))
    require(both-opposed <= min(a["aligned"], b["aligned"])+min(a["opposite"], b["opposite"]))
    return dict(assigned=cap, unknown=0, miss=cap-n, joint=n, focus=a, reference=b,
                net_difference=a["net"]-b["net"], only_focus=a["flips"]-both, only_reference=b["flips"]-both,
                both_flip=both, opposite_flips=opposed)


def _edges(raw, pair):
    complete = pair["eight_joint"]
    cap = 4*complete
    answers = pair["joint_deliveries"]
    coefs = pair["all_delivered_terms"]
    axes = {}
    for key in AXES:
        cells = raw["axes"][key]
        all_edges = _axis(cells["observed"], 128)
        full = _axis(cells["complete"], cap)
        require(full["joint"] == cap and max(cap, answers-128) <= all_edges["joint"] <= answers//2)
        if key == "price":
            require(all_edges["joint"] <= min(pair["original_joint"], pair["repriced_joint"]))
        for arm in ("focus", "reference"):
            require(all(full[arm][k] <= all_edges[arm][k] for k in MOVES))
        for field in ("only_focus", "only_reference", "opposite_flips", "both_flip"):
            require(full[field] <= all_edges[field])
        require(full["both_flip"]-full["opposite_flips"] <= all_edges["both_flip"]-all_edges["opposite_flips"])
        if complete:
            require(2*full["net_difference"] == coefs[key]["sum_numerators"])
            fixed = [full[arm]["fixed_a"]-full[arm]["fixed_b"] for arm in ("focus", "reference")]
            require(2*(fixed[0]-fixed[1]) == coefs["invariant"]["sum_numerators"])
        axes[key] = dict(observed=all_edges, complete=full)
    return dict(assigned=32, complete=complete, axes=axes)


def _vertices(terms):
    # Invert the eight contrasts. Each index recovers one across-history
    # action difference, without exposing which histories contributed it.
    if not terms:
        return (0,)*8
    values = []
    for i in range(8):
        numerator = sum(terms[k]["sum_numerators"]*signs[i] for k, signs in zip(TERMS, SIGNS, strict=True))
        require(numerator % 8 == 0 and abs(numerator) <= 8*64)
        values.append(numerator//8)
    return values


def _split(pair, mirrors, focus, ref):
    """Separate paid route differences from one-sided delivery in the very same numerator."""
    all_cells = _vertices(pair["terms"])
    full_cells = _vertices(pair["all_delivered_terms"])
    common, residual = [0]*8, [0]*8
    n = pair["eight_joint"]
    for j, label in enumerate(CATEGORIES):
        grid = mirrors[label]["original_by_repriced"]
        for k, matrix in ((j, grid), (7-j, list(zip(*grid, strict=True)))):
            more, less, same, miss, _ = map(sum, matrix)
            factor = -2 if k < 4 else 2
            common[k] = factor*(more-less)
            residual[k] = all_cells[k]-common[k]
            require(abs(residual[k]) <= miss and full_cells[k] % 2 == 0)
            # A complete history must be drawn from the jointly delivered entries.
            low = max(0, n-less-same)-min(n, less)
            high = min(n, more)-max(0, n-more-same)
            require(low <= full_cells[k]//factor <= high)

    single = 0
    for price, part in zip(PRICES, (residual[:4], residual[4:]), strict=True):
        one = focus[price]["delivered"]+ref[price]["delivered"]-2*pair[price+"_joint"]
        require(sum(map(abs, part)) <= one and (one-sum(part)) % 2 == 0)
        single += one

    def contrast(vector):
        return {key: sum(x*w for x, w in zip(vector, SIGNS[i], strict=True))
                for key, i in zip(AXES, (4, 2, 1), strict=True)}

    paired, unmatched = contrast(common), contrast(residual)
    require(-6*paired["price"] == (pair["bill_difference"] or 0))
    parts = {}
    for v in (paired, unmatched):
        v["name_minus_position"] = v["name"]-v["position"]
    for k in paired:
        total = pair["terms"][k]["sum_numerators"]
        require(total == paired[k]+unmatched[k])
        parts[k] = dict(total=total, both_delivered=paired[k], one_delivered=unmatched[k])
    return dict(divisor=256, both=pair["joint_deliveries"], one=single,
                neither=256-pair["joint_deliveries"]-single, numerators=parts)


def _directions(raw, pair, split, mirrors):
    tables = {}
    for key in GATES:
        matrix = raw[key]
        require(len(matrix) == 3 and all(len(r) == 4 for r in matrix))
        data = [[_number(n, 32) for n in r] for r in matrix]
        test = pair["tests"][key]
        require([sum(r) for r in data] == [test[k] for k in ("positive", "tied", "negative")])
        positive, _, negative, none = map(sum, zip(*data, strict=True))
        require(sum(data[i][i] for i in range(3)) >= pair["eight_joint"])
        labels = CATEGORIES if key == "name" else ("letter_costly", "row_costly")
        available = 0
        for label in labels:
            grid = mirrors[label]["original_by_repriced"]
            available += sum(sum(r[:3]) for r in grid)+sum(sum(r) for r in grid[:3])
        require(32-none <= available <= 2*len(labels)*(32-none))
        delta = split["numerators"][key]["both_delivered"]
        step = 2 if key == "name" else 4
        require(step*positive-16*negative <= delta <= 16*positive-step*negative and delta % step == 0)
        tables[key] = data
    return tables


def _build(source):
    data = source["science"]
    arms, patterns = {}, {}
    for arm in ARMS:
        arms[arm], patterns[arm] = _arm(data["arms"][arm], data["exact_patterns"][arm])
    comparisons, differences, bills, edges = {}, {}, {}, {}
    attribution, vote_support = {}, {}
    for a, b in PAIRS:
        key = a+"_vs_"+b
        row = _effect(data["differences"][key], arms[a], arms[b], a == "procedure")
        mirrors = source["descriptive_mirrors"]["comparisons"][key]
        comparisons[key] = {k: _mirror(mirrors[k], row["eight_joint"]) for k in CATEGORIES}
        bills[key] = {p: {k: source["matched_bills"][key][p][k] for k in ("focus", "reference")}
                      for p in PRICES}
        _costs(row, comparisons[key], bills[key], arms[a], arms[b])
        attribution[key] = _split(row, comparisons[key], arms[a], arms[b])
        if row["tests"]:
            vote_support[key] = _directions(source["vote_support"][key], row, attribution[key], comparisons[key])
        differences[key] = row
        edges[key] = _edges(source["edges"][key], row)
    for term in TERMS:
        ab, ac, cb = [d["terms"][term]["sum_numerators"] for d in differences.values()]
        require(ab == ac+cb)
    primary = [(d, k) for d in differences.values() for k in d["tests"]]
    require(len(primary) == 4)
    passed = all(d["tests"][k]["available_positive"] for d, k in primary)
    aligned = all(d["eight_joint"] and d["all_delivered_terms"][k]["sum_numerators"] > 0
                  for d, k in primary)
    return dict(protocol="v65-two-solutions", assigned=768, observed=768, unknown=0,
                science=dict(arms=arms, differences=differences, exact_patterns=patterns,
                             name_screen_passed=passed, joint_directions_positive=aligned),
                descriptive_mirrors=dict(states=list(STATES), comparisons=comparisons),
                matched_bills=bills, edges=edges, delivery_split=attribution, vote_support=vote_support)


def verify_summary(summary):
    """Validate the aggregate identities and reject non-whitelisted fields."""
    try:
        _same(_build(summary), summary)
    except (KeyError, TypeError, IndexError, ValueError) as err:
        raise ValueError("Invalid v65 aggregate or unexpected fields") from err


def public_summary(groups, panels, science, descriptive_mirrors, edges):
    """After full cold reconstruction only. Exclude transport and individual data."""
    summary = _build(invoice_counts(groups, panels))
    _same(summary["science"], science)
    _same(summary["descriptive_mirrors"], descriptive_mirrors)
    _same(summary["edges"], edges)
    verify_summary(summary)
    return summary


def from_verified_rows(groups, seed, rows, science, descriptive_mirrors):
    """Use the ordered cold checkpoints for the same lock as the primary ledger."""
    from .rollup_cue_design import allocate, assignment
    from .rollup_cue_edges import edges

    panels = {g["owner"]: {k: {} for k in ARMS} for g in groups}
    for row, (slot, owner, cell, arm) in zip(rows, assignment(allocate(seed)), strict=True):
        _same([row[k] for k in ("slot", "owner", "cell", "arm")], [slot, owner, list(cell), arm])
        require(cell not in panels[owner][arm])
        panels[owner][arm][cell] = row["result"]
    return public_summary(groups, panels, science, descriptive_mirrors, edges(groups, panels))
