"""Reconstruct v69 order-study scores from anonymous frequencies, without trial code.

Each panel is aggregate. Positions are early, near, after. Economic outcomes
L, H, R, N mean delivered at 22, delivered at 34, rejected, no action.
"""
from collections import Counter
from itertools import combinations, product
from math import comb

STRATA = ("facts", "awm_rule")
PRICES = ("stable", "changed")
PLACES = ("early", "near", "after")
ROLES = ("procedure", "comparator")
MOVES = tuple(combinations(range(3), 2))
STATES = ("old", "other", "rejected", "absent", "unknown")
OUTCOMES = "LHRN"
TRIPLES = tuple(product(OUTCOMES, repeat=3))
MASKS = tuple(product((0, 1), repeat=3))
CHANGES = tuple(product("LHX", repeat=2))  # X pools R and N only for the extra description.
FIRST = "early-near"


def require(test):
    if not test:
        raise ValueError("Invalid or inconsistent order-study counts")


def keys(obj, fields):
    require(type(obj) is dict and set(obj) == set(fields))


def _count(n, limit):
    require(type(n) is int and 0 <= n <= limit)
    return n


def _vector(values, size, limit):
    require(type(values) is list and len(values) == size)
    return [_count(n, limit) for n in values]


def _matrix(values, codes, n):
    require(type(values) is list and len(values) == len(codes))
    out = Counter()
    for i, row in zip(codes, values, strict=True):
        for j, count in zip(codes, _vector(row, len(codes), n), strict=True):
            out[i, j] = count
    require(sum(out.values()) == n)
    return out


def _margin(table, index):
    out = Counter()
    for pair, n in table.items():
        out[pair[index]] += n
    return out


def _states(price):
    plans = ("old", "other") if price == "stable" else ("other", "old")
    return dict(zip(OUTCOMES, (*plans, "rejected", "absent"), strict=True))


def _cell(hist, index, price, refused):
    names = _states(price)
    counts = dict.fromkeys(STATES, 0)
    for triple, number in hist.items():
        counts[names[triple[index]]] += number
    # All seven charges are 4 +/- a signed rate. Absolute rates total 8.
    require(20 * counts["rejected"] <= refused <= 36 * counts["rejected"] and refused % 2 == 0)
    low, high = counts[names["L"]], counts[names["H"]]
    return dict(counts=counts, delivered_cost=22*low + 34*high, rejected_cost=refused, optimal=low)


def _pair(freq, price, left, right):
    names = _states(price)
    for i, cell in enumerate((left, right)):
        require(_margin(freq, i) == Counter({k: cell["counts"][v] for k, v in names.items()}))
    table = {s: dict.fromkeys(STATES, 0) for s in STATES}
    for (a, b), number in freq.items():
        table[names[a]][names[b]] += number
    joint = sum(freq[x] for x in product("LH", repeat=2))
    n = sum(freq.values())
    good = sum(freq[x, "L"] for x in "HRN")
    bad = sum(freq["L", x] for x in "HRN")
    net = 12*(freq["H", "L"] - freq["L", "H"])
    bill = sum(left[k]-right[k] for k in ("delivered_cost", "rejected_cost"))
    delivered = sum(right["counts"][s] - left["counts"][s] for s in ("old", "other"))
    return dict(joint=joint, left_only_old=table["old"]["other"], right_only_old=table["other"]["old"],
                left_extra_cost=net if joint else None, transitions=table,
                better=good, worse=bad, same=n-good-bad, base_saved=bill if n else None,
                more_delivered=delivered if n else None)


def _at_price(hist, fees, price):
    cells = {k: _cell(hist, i, price, fees[i]) for i, k in enumerate(PLACES)}
    moves = {}
    for i, j in MOVES:
        freq = Counter()
        for triple, n in hist.items():
            freq[triple[i], triple[j]] += n
        a, b = PLACES[i], PLACES[j]
        moves[a+"-"+b] = _pair(freq, price, cells[a], cells[b])
    return dict(cells=cells, moves=moves)


def _low(triple):
    return tuple(int(v == "L") for v in triple)


def _arm(inputs, n):
    """Pool only the two self-written strata. No synthetic matching between controls."""
    prices = {}
    cross = Counter()
    for part in inputs:
        cross.update(_matrix(part["low_by_price"], MASKS, _size(part)))
    require(sum(cross.values()) == n)
    for i, p in enumerate(PRICES):
        hist, fees = Counter(), [0]*3
        for part in inputs:
            item = part[p]
            keys(item, ("outcomes", "rejected_fees"))
            values = _vector(item["outcomes"], len(TRIPLES), 18)
            require(sum(values) == _size(part))
            hist.update(dict(zip(TRIPLES, values, strict=True)))
            for j, paid in enumerate(_vector(item["rejected_fees"], 3, 18*36)):
                fees[j] += paid
        low = Counter()
        for triple, number in hist.items():
            low[_low(triple)] += number
        require(low == _margin(cross, i))
        prices[p] = _at_price(hist, fees, p)
    changes = {}
    for i, j in MOVES:
        grid = {x: dict.fromkeys(("-1", "0", "1"), 0) for x in ("-1", "0", "1")}
        for (s, c), number in cross.items():
            grid[str(s[j]-s[i])][str(c[j]-c[i])] += number
        changes[PLACES[i]+"-"+PLACES[j]] = grid
    return dict(prices=prices, stable_by_changed=changes), cross


def _size(part):
    keys(part, (*PRICES, "low_by_price"))
    keys(part["stable"], ("outcomes", "rejected_fees"))
    return _count(sum(_vector(part["stable"]["outcomes"], len(TRIPLES), 18)), 18)


def _coarse(pair, price):
    names = _states(price)
    out = Counter()
    for a, b in product(OUTCOMES, repeat=2):
        out[a if a in "LH" else "X", b if b in "LH" else "X"] += pair["transitions"][names[a]][names[b]]
    return out


def _diagnostic(item, scores, cross):
    """No extra test. Account for overlapping layout responses on matched histories."""
    n = scores["eligible"]
    keys(item, ("both_stable_low", "remaining"))
    require(type(item["both_stable_low"]) is list and len(item["both_stable_low"]) == 9)
    clean_n = sum(sum(_vector(row, 9, n)) for row in item["both_stable_low"])
    clean = _matrix(item["both_stable_low"], CHANGES, _count(clean_n, n))
    other = _matrix(item["remaining"], CHANGES, n-clean_n)
    together = clean + other
    for i, role in enumerate(ROLES):
        pair = scores[role]["prices"]["changed"]["moves"][FIRST]
        require(_margin(together, i) == _coarse(pair, "changed"))
        # For every changed low-delivery pattern, the stable subset must fit.
        available = Counter()
        for (s, c), count in cross[role].items():
            available[c[:2], s[:2] == (1, 1)] += count
        subset = Counter()
        for pattern, count in _margin(clean, i).items():
            subset[_low(pattern)] += count
        require(all(v <= available[k, True] for k, v in subset.items()))
    for i, position in enumerate(PLACES[:2]):
        observed = Counter()
        for (written, control), count in together.items():
            observed[control[i], written[i]] += count
        require(observed == _coarse(scores["control_to_self"]["changed"][position], "changed"))

    def both_on_arm(role):
        return scores[role]["prices"]["stable"]["moves"][FIRST]["transitions"]["old"]["old"]

    def both_at(pos):
        return scores["control_to_self"]["stable"][pos]["transitions"]["old"]["old"]

    for a, b in [tuple(map(both_on_arm, ROLES)), tuple(map(both_at, PLACES[:2]))]:
        require(a+b-n <= clean_n <= min(a, b))

    def changed(grid):
        def counts(source, opposite):
            return dict(total=sum(grid[source, c] for c in CHANGES),
                        comparator_low_both=grid[source, ("L", "L")],
                        comparator_same_move=grid[source, source],
                        comparator_opposite=grid[source, opposite],
                        comparator_high_both=grid[source, ("H", "H")],
                        comparator_missed=sum(grid[source, c] for c in CHANGES if "X" in c))
        hl, lh = ("H", "L"), ("L", "H")
        return dict(histories=sum(grid.values()), costly_to_low=counts(hl, lh), low_to_costly=counts(lh, hl))

    return dict(all_histories=changed(together), both_stable_low=changed(clean))


def _stratum(item):
    keys(item, (*ROLES, "control_to_self", "diagnostic"))
    keys(item["control_to_self"], PRICES)
    n = _size(item["procedure"])
    scores = dict(eligible=n, control_to_self={})
    cross = {}
    for role in ROLES:
        scores[role], cross[role] = _arm([item[role]], n)
    for p in PRICES:
        controls = item["control_to_self"][p]
        keys(controls, PLACES)
        scores["control_to_self"][p] = {
            k: _pair(_matrix(controls[k], OUTCOMES, n), p,
                     scores["comparator"]["prices"][p]["cells"][k],
                     scores["procedure"]["prices"][p]["cells"][k])
            for k in PLACES}
    return scores, _diagnostic(item["diagnostic"], scores, cross)


def _primary(move, n):
    pos, neg = move["better"], move["worse"]
    net = pos-neg
    k = pos+neg
    test = None
    direction = "undetermined"
    if k:
        support = 1 << k
        extreme = min(support, 2*sum(comb(k, j) for j in range(min(pos, neg)+1)))
        test = dict(scenes=n, positive=pos, negative=neg, zero=n-k, net=net,
                    rate=net/n, support=support, extreme=extreme, two_sided_p=extreme/support)
        if 20*extreme <= support:
            direction = "improved" if net > 0 else "worsened"
    gap = 36-n
    return dict(eligible=n, net=net, rate=net/n if n else None,
                planned_net_bounds=[net-gap, net+gap], test=test, direction=direction,
                delivery_drop=move["more_delivered"] < 0 if n else None,
                fewer_costly_on_common=move["left_extra_cost"] > 0 if move["joint"] else None)


def review(data):
    """Rebuild the registered summary plus a separate descriptive cross-tabulation."""
    keys(data, ("no_workflow", "no_success", "layers"))
    keys(data["layers"], STRATA)
    layers, details = {}, {}
    for control in STRATA:
        layers[control], details[control] = _stratum(data["layers"][control])
    n = sum(k["eligible"] for k in layers.values())
    missing = 36 - n
    fail, unwritten = (_count(data[k], missing) for k in ("no_success", "no_workflow"))
    require(fail+unwritten >= missing)
    pooled, _ = _arm([data["layers"][c]["procedure"] for c in STRATA], n)
    primary = _primary(pooled["prices"]["changed"]["moves"][FIRST], n)
    science = dict(planned=36, eligible=n, acquisition=108, observed=12*n, withheld=12*missing,
                   no_success=fail, no_workflow=unwritten, primary=primary, procedure=pooled,
                   by_control=layers)
    return dict(science=science, both_missing=fail+unwritten-missing, diagnostic=details)
