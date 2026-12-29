"""Offline v68 checks from two-way tables and anonymous four-choice counts.

No network, configuration, sample order or experiment directory is needed to
review an aggregate. Only anonymous_counts imports the frozen trial scorer.
"""
from collections import Counter
from itertools import product

from .rollup_scope_public import _cell, _integer, _keys, _pair as check_pair_shape
from .rollup_scope_review import (ARMS, PRICES, STATES, _counts, _cross, _interaction,
                                  _pair, _require, _size)

LAYOUTS = ("compact", "early", "near")
STARTS = LAYOUTS[:2]
MOVES = (("compact", "near"), ("early", "near"), ("compact", "early"))
BETWEEN = (("procedure", "awm_rule"), ("procedure", "facts"), ("awm_rule", "facts"))
FOUR = ("procedure", "awm_rule")
SYMBOLS = ("0", "1", "x")
PATTERNS = tuple("".join(k) for k in product(SYMBOLS, repeat=4))


def _check(test):
    _require(test, "Inconsistent v68 aggregate")


def _key(left, right):
    return left + "_minus_" + right


def _choice(action, price):
    if action is None or not action["delivered"]:
        return "x"
    _check(action["cost"] in (22, 34))
    return str(int(action["cost"] == (34 if price == "changed" else 22)))


def _observations(panels, price, start):
    """Each history contributes to one of 81 bins, without an identifier."""
    table = dict.fromkeys(PATTERNS, 0)
    for panel in panels.values():
        code = "".join(_choice(panel[price, a, tag], price) for a in FOUR for tag in (start, "near"))
        table[code] += 1
    return table


def _by_bill(panel, price, arm, layout):
    action = panel[price, arm, layout]
    if action is None:
        return "unknown"
    if action["delivered"]:
        return "old" if _choice(action, price) == "1" else "other"
    return "rejected" if action["operations"] else "absent"


def _check_rows(panels, summary):
    """Independently count operation charges and the two prices on the same histories."""
    for arm in ARMS:
        for price, tag in product(PRICES, LAYOUTS):
            rows = summary["by_price"][price]["arms"][arm]["layouts"][tag]
            status = [_by_bill(r, price, arm, tag) for r in panels.values()]
            _check(rows["counts"] == {k: status.count(k) for k in STATES})
            paid = sum(r[price, arm, tag]["cost"] for r, k in zip(panels.values(), status, strict=True)
                       if k == "rejected")
            _check(rows["rejected_cost"] == paid)
        for start in STARTS:
            pairs = Counter()
            for row in panels.values():
                moves = []
                for p in PRICES:
                    a, b = (_choice(row[p, arm, t], p) for t in (start, "near"))
                    moves.append("None" if "x" in (a, b) else str(int(b)-int(a)))
                pairs[tuple(moves)] += 1
            table = summary["stable_by_changed"][arm][start]
            _check(all(table[i][j] == pairs[i, j] for i in table for j in table[i]))


def anonymous_counts(rows, expected):
    """After independent verification and settlement, release only whitelisted counts."""
    from rigidity_benchmark.rollup_context_pairs import evaluate

    panels = {i: {} for i in range(32)}
    for row in rows:
        owner = row["owner"]
        _check(type(owner) is int and 1 <= owner <= 32)
        price, layout = row["cell"]
        key = price, row["arm"], layout
        panel = panels[owner-1]
        _check(key not in panel)
        panel[key] = row["result"]
    summary = evaluate(panels)
    _check(summary == expected)
    hist = {p: {s: _observations(panels, p, s) for s in STARTS} for p in PRICES}
    data = dict(summary=summary, four_choices=hist)
    review(data)
    _check_rows(panels, summary)
    return data


def _states(table):
    return {s: sum(table[s].values()) for s in STATES}


def _mate(pair, price, left=None, right=None):
    check_pair_shape(pair)
    t = pair["transitions"]
    for r in t.values():
        _keys(r, STATES)
        for n in r.values():
            _size(n)
    if left is None:
        left = _states(t)
        right = {s: sum(r[s] for r in t.values()) for s in STATES}
    return _pair(pair, left, right, price)


def _coarse(pair):
    """Collapse only the non-deliveries for checking the four-way margins."""
    code = {"old": "1", "other": "0", "rejected": "x", "unknown": "x", "absent": "x"}
    counts = Counter()
    for left, row in pair["transitions"].items():
        for right, n in row.items():
            counts[code[left] + code[right]] += n
    return counts


def _effect_shape(effect):
    _keys(effect, ("four_delivered", "counts", "total", "old_count_bounds",
                   "worst_adjusted", "sign_reference", "adjusted"))
    _keys(effect["counts"], ("-2", "-1", "0", "1", "2"))
    for n in effect["counts"].values():
        _size(n)
    _size(effect["four_delivered"])
    _check(type(effect["old_count_bounds"]) is list and len(effect["old_count_bounds"]) == 2)
    for n in effect["old_count_bounds"]:
        _integer(n)
    if effect["total"] is not None:
        _integer(effect["total"])
    for k in ("worst_adjusted", "sign_reference", "adjusted"):
        x = effect[k]
        _check(x is None or (type(x) in (int, float) and 0 <= x <= 1))


def _four(table, price, start, hist, test):
    _keys(hist, PATTERNS)
    _check(sum(_size(x) for x in hist.values()) == 32)
    gap = table["gaps"][start]
    _keys(gap, ("effect", "on_four"))
    _keys(gap["on_four"], FOUR)
    _effect_shape(gap["effect"])
    complete = {k: n for k, n in hist.items() if "x" not in k}
    move = _key(start, "near")

    def margin(first, second, subset):
        c = Counter()
        for k, n in subset.items():
            c[k[first] + k[second]] += n
        return c

    # Both time-pairs and both same-layout material comparisons must agree.
    paid = {}
    for i, arm in enumerate(FOUR):
        all_pairs = table["arms"][arm]["moves"][move]
        pair = gap["on_four"][arm]
        bill = _mate(pair, price)
        _check(_coarse(all_pairs) == margin(i*2, i*2+1, hist))
        _check(_coarse(pair) == margin(i*2, i*2+1, complete))
        paid[arm] = bill["net"]
    for i, layout in enumerate((start, "near")):
        pair = table["contrasts"][layout][_key(*FOUR)]
        _check(_coarse(pair) == margin(i, i+2, hist))

    intervals, changes = Counter(), Counter()
    for k, n in hist.items():
        if not n:
            continue
        values = [(a-b)-(c-d) for a, b, c, d in
                  product(*[(0, 1) if x == "x" else (int(x),) for x in k])]
        intervals[min(values), max(values)] += n
        if "x" not in k:
            a, b, c, d = map(int, k)
            changes[a-b, c-d] += n
    ranges = [[lo, hi, n] for (lo, hi), n in sorted(intervals.items())]
    votes = _interaction(gap["effect"], ranges, test)

    def sources(d):
        return dict(procedure_only=changes[d, 0], demo_only=changes[0, -d],
                    both=changes[d, -d])

    positive, negative = sources(1), sources(-1)
    _check(sum(positive.values()) == votes["positive"] and sum(negative.values()) == votes["negative"])
    _check(sum(changes.values()) == gap["effect"]["four_delivered"])
    if sum(changes.values()):
        unit = 12 if price == "changed" else -12
        _check(paid[FOUR[0]] - paid[FOUR[1]] == unit * gap["effect"]["total"])
    supports_saving = (price == "changed" and votes["delivered_direction"] == 1
                       and paid["procedure"] > 0 and paid["awm_rule"] >= 0)
    return dict(votes=votes, positive=positive, negative=negative, net_saved=paid,
                procedure_saving_on_four=supports_saving, missing=32-sum(changes.values()))


def _reverse(bill):
    # Moves below compare start-minus-near. The price grid is near-minus-start.
    values = bill["changes"]
    return dict(changes={"1": values["-1"], "-1": values["1"], "0": values["0"], "None": values["None"]})


def review(data):
    """Public consistency audit. It cannot authenticate raw observations."""
    _keys(data, ("summary", "four_choices"))
    _keys(data["four_choices"], PRICES)
    s = data["summary"]
    _keys(s, ("assigned", "histories", "observed", "by_price", "stable_by_changed"))
    for k in ("assigned", "histories", "observed"):
        _integer(s[k])
    _keys(s["by_price"], PRICES)
    _keys(s["stable_by_changed"], ARMS)
    observed = 0
    bills, check = {}, {}
    for price in PRICES:
        t = s["by_price"][price]
        _keys(t, ("arms", "contrasts", "gaps"))
        _keys(t["arms"], ARMS)
        _keys(t["contrasts"], LAYOUTS)
        _keys(t["gaps"], STARTS)
        _keys(data["four_choices"][price], STARTS)
        bills[price] = {}
        counts = {}
        for a in ARMS:
            arm = t["arms"][a]
            _keys(arm, ("layouts", "moves"))
            _keys(arm["layouts"], LAYOUTS)
            _keys(arm["moves"], [_key(*m) for m in MOVES])
            for tag in LAYOUTS:
                item = arm["layouts"][tag]
                _cell(item)
                counts[a, tag] = _counts(item, price)
                observed += 32 - counts[a, tag]["unknown"]
            for l, r in MOVES:
                k = _key(l, r)
                bills[price][a, k] = _mate(arm["moves"][k], price, counts[a, l], counts[a, r])
        for layout in LAYOUTS:
            items = t["contrasts"][layout]
            _keys(items, [_key(*pair) for pair in BETWEEN])
            for a, b in BETWEEN:
                _mate(items[_key(a, b)], price, counts[a, layout], counts[b, layout])
        test = price == "changed" and s["observed"] == 576
        check[price] = {z: _four(t, price, z, data["four_choices"][price][z], test) for z in STARTS}
    _check((s["assigned"], s["observed"], s["histories"]) == (576, observed, 32))
    for a in ARMS:
        grids = s["stable_by_changed"][a]
        _keys(grids, STARTS)
        for z in STARTS:
            left, right = (bills[p][a, _key(z, "near")] for p in PRICES)
            _cross(grids[z], _reverse(left), _reverse(right))
    return check
