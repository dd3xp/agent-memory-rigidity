"""Post-closure v67 checks. No transport or live-run reader.

Only anonymous counts cross the boundary. The public review uses only the
standard library, with an independent check of the worst completion.
"""

from collections import Counter
from itertools import product
from math import comb


ARMS = ("facts", "procedure", "awm_rule")
LABELS = ("neutral", "record", "method")
PRICES = ("stable", "changed")
STATES = ("old", "other", "rejected", "absent", "unknown")
CHANGES = ("1", "0", "-1", "None")


def _require(condition, error):
    if not condition:
        raise ValueError(error)


def _size(n):
    _require(type(n) is int and 0 <= n <= 32, "Expected a count of histories")
    return n


def _range_counts(panels, price, arm):
    """Use verified bills instead of matching the name of the old plan."""
    def possibilities(action):
        if action is None or not action["delivered"]:
            return (0, 1)
        price_of_old = 34 if price == "changed" else 22
        return (int(action["cost"] == price_of_old),)

    ranges = Counter()
    for panel in panels.values():
        options = [possibilities(panel[price, a, tag])
                   for a in (arm, "facts") for tag in ("method", "record")]
        values = [a-b-c+d for a, b, c, d in product(*options)]
        ranges[min(values), max(values)] += 1
    return [[lo, hi, count] for (lo, hi), count in sorted(ranges.items())]


def anonymous_counts(rows, expected):
    """For use on verified, settled records only. Never forward the input dicts."""
    from rigidity_benchmark.rollup_scope_pairs import evaluate

    panels = {i: {} for i in range(32)}
    for row in rows:
        owner = row["owner"]
        _require(type(owner) is int and 1 <= owner <= 32, "Invalid history")
        price, tag = row["cell"]
        key = (price, row["arm"], tag)
        panel = panels[owner-1]
        _require(key not in panel, "Duplicate assignment")
        panel[key] = row["result"]
    summary = evaluate(panels)
    _require(summary == expected, "Science receipt differs")
    ranges = {p: {a: _range_counts(panels, p, a) for a in ARMS[1:]} for p in PRICES}
    output = dict(summary=summary, ranges=ranges)
    review(output)
    return output


def _p(positive, negative):
    n = positive + negative
    tail = sum(comb(n, i) for i in range(min(positive, negative) + 1))
    return min(1, 2 * tail / 2**n)


def _worst(intervals):
    # Each attainable set is an integer interval. A flexible vote can abstain.
    # If forced votes can be tied the maximum is 1. Otherwise take every
    # possible minority vote and only the forced majority votes.
    for sign in (1, -1):
        forced = sum(min(sign*lo, sign*hi) > 0 for lo, hi in intervals)
        opposing = sum(min(sign*lo, sign*hi) < 0 for lo, hi in intervals)
        if forced > opposing:
            return min(1, 2 * _p(forced, opposing))
    return 1


def _interaction(result, ranges, test):
    intervals = []
    for lo, hi, count in ranges:
        _require(type(lo) is type(hi) is int and -2 <= lo <= hi <= 2 and _size(count),
                 "Invalid completion range")
        intervals.extend([(lo, hi)] * count)
    _require(len(intervals) == 32, "Wrong number of histories")
    complete = [lo for lo, hi in intervals if lo == hi]
    bounds = [sum(side) for side in zip(*intervals)]
    wins = sum(x > 0 for x in complete)
    losses = sum(x < 0 for x in complete)
    balance = sum(complete)
    p = _p(wins, losses) if test and wins + losses else None
    adjusted = min(1, 2*p) if p is not None else None
    worst = _worst(intervals) if test else None
    _require(result == dict(four_delivered=len(complete), total=balance if complete else None,
                            counts={str(v): complete.count(v) for v in range(-2, 3)},
                            old_count_bounds=bounds, sign_reference=p, adjusted=adjusted,
                            worst_adjusted=worst), "Interaction or missing-data check failed")
    supported = adjusted is not None and adjusted <= .05 and (wins-losses)*balance > 0
    direction = (1 if balance > 0 else -1) if supported else None
    robust = supported and worst <= .05 and min(direction*b for b in bounds) > 0
    return dict(positive=wins, negative=losses, ties=complete.count(0),
                delivered_direction=direction, survives_missing=robust)


def _pair(pair, left, right, price):
    table = pair["transitions"]
    _require(set(table) == set(STATES) and all(set(t) == set(STATES) for t in table.values()),
             "Unexpected outcome")
    for state in STATES:
        _require(sum(_size(n) for n in table[state].values()) == left[state]
                 and sum(table[t][state] for t in STATES) == right[state], "Marginal mismatch")
    old = table["old"]["other"]
    other = table["other"]["old"]
    same = table["old"]["old"] + table["other"]["other"]
    joint = same + old + other
    more, less = (old, other) if price == "changed" else (other, old)
    net = 12*(more-less) if joint else None
    _require((pair["joint"], pair["left_only_old"], pair["right_only_old"], pair["left_extra_cost"])
             == (joint, old, other, net), "Cost or switch mismatch")
    return dict(joint=joint, more=more, less=less, net=net,
                changes={"1": old, "-1": other, "0": same, "None": 32-joint})


def _cross(table, left, right):
    _require(set(table) == set(CHANGES) and all(set(t) == set(CHANGES) for t in table.values()),
             "Unexpected change")
    for key in CHANGES:
        _require(sum(_size(n) for n in table[key].values()) == left["changes"][key]
                 and sum(table[t][key] for t in CHANGES) == right["changes"][key],
                 "Direction table differs from paired decisions")


def _counts(cell, price):
    counts = cell["counts"]
    _require(set(counts) == set(STATES) and sum(_size(n) for n in counts.values()) == 32,
             "Wrong cell")
    old, other = (34, 22) if price == "changed" else (22, 34)
    _require(cell["delivered_cost"] == old * counts["old"] + other * counts["other"],
             "Tariff mismatch")
    return counts


def review(data):
    """Recheck an anonymous release and return directional votes and paired bills."""
    summary = data["summary"]
    observed = 0
    bills, votes = {}, {}
    for price in PRICES:
        table = summary["by_price"][price]
        arms = table["arms"]
        counts = {(a, t): _counts(arms[a]["labels"][t], price) for a, t in product(ARMS, LABELS)}
        observed += sum(32-v["unknown"] for v in counts.values())
        bills[price] = comparisons = {}
        for a in ARMS:
            for left, right in (("method", "record"), ("method", "neutral"), ("neutral", "record")):
                key = f"{left}_minus_{right}"
                comparisons[f"{a}_{key}"] = _pair(arms[a]["pairs"][key], counts[a, left],
                                                   counts[a, right], price)
        for tag in LABELS:
            comparisons[f"procedure_minus_rule_{tag}"] = _pair(
                table["procedure_minus_rule"][tag], counts["procedure", tag], counts["awm_rule", tag], price)
        _cross(table["neutral_directions"], comparisons["procedure_neutral_minus_record"],
               comparisons["awm_rule_method_minus_neutral"])
    _require((summary["assigned"], summary["observed"], summary["histories"]) == (576, observed, 32),
             "Roster mismatch")
    for arm in ARMS:
        name = f"{arm}_method_minus_record"
        _cross(summary["stable_by_changed"][arm], bills["stable"][name], bills["changed"][name])
    for price in PRICES:
        test = price == "changed" and observed == 576
        results = summary["by_price"][price]["vs_facts"]
        votes[price] = {a: _interaction(results[a], data["ranges"][price][a], test) for a in ARMS[1:]}
    return dict(bills=bills, votes=votes)
