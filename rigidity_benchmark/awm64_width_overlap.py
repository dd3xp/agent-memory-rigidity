"""What can the public, complete 3.5 counts identify across solution sets?

Each table has eight anonymous counts, indexed by a three-bit mask (2, 8, 16).
No reconstruction of the order, writers, memories or individual records.
"""

from itertools import product


WIDTHS = ("2", "8", "16")
BITS = (4, 2, 1)


def _check(ok):
    if not ok:
        raise ValueError("Incompatible one-direction aggregates")


def _counts(values, n):
    _check(len(values) == n and all(type(x) is int and x >= 0 for x in values))


def _margins(t):
    return tuple(sum(t[i] for i in range(8) if i & b) for b in BITS)


def compatible(margins, frequency, wide_difference):
    """All 2 x 2 x 2 tables consistent with these three anonymous summaries.

    Requires a binary contrast. If there are reverse switches, a zero net can
    hide opposed switches and this reduction is invalid.
    """
    _counts(margins, 3)
    _counts(frequency, 4)
    _counts(wide_difference, 3)
    none, once, twice, all_three = frequency
    minus, tied, plus = wide_difference
    _check(sum(frequency) == sum(wide_difference))
    # The intersection of the extreme widths equals the low margin minus
    # those lost at the high width. Only one two-width cell remains free.
    low_high = margins[0] - minus - all_three
    tables = set()
    for low_mid in range(twice + 1):
        mid_high = twice - low_high - low_mid
        low = minus - low_mid
        high = plus - mid_high
        mid = once - low - high
        t = (none, high, mid, mid_high, low, low_high, low_mid, all_three)
        if min(t) >= 0 and _margins(t) == tuple(margins) and none + mid + low_high + all_three == tied:
            tables.add(t)
    _check(tables)
    return tables


def _retain(t, bit, drop):
    """Thin one column at a time, preserving overlap with the other two."""
    slots = [i for i in range(8) if i & bit]
    for choice in product(*(range(min(t[i], drop) + 1) for i in slots)):
        if sum(choice) == drop:
            child = list(t)
            for k, n in zip(slots, choice, strict=True):
                child[k] -= n
                child[k ^ bit] += n
            yield tuple(child)


def nested(tables, wanted):
    """Possible overlap when applying another necessary condition at each width."""
    _counts(wanted, 3)
    for bit, count in zip(BITS, wanted, strict=True):
        candidates = set()
        for t in tables:
            drop = sum(t[i] for i in range(8) if i & bit) - count
            if drop >= 0:
                candidates.update(_retain(t, bit, drop))
        _check(candidates)
        tables = candidates
    return tables


def _ranges(tables):
    def bounds(f):
        values = [f(t) for t in tables]
        return [min(values), max(values)]

    return dict(affected=bounds(lambda t: sum(t[1:])),
                at_least_two=bounds(lambda t: t[3] + t[5] + t[6] + t[7]),
                all_three=bounds(lambda t: t[7]),
                low_mid=bounds(lambda t: t[6] + t[7]),
                low_high=bounds(lambda t: t[5] + t[7]),
                mid_high=bounds(lambda t: t[3] + t[7]),
                low_without_high=bounds(lambda t: t[4] + t[6]),
                high_without_low=bounds(lambda t: t[1] + t[3]),
                any_adjacent_drop=bounds(lambda t: t[4] + t[5] + t[2] + t[6]))


def describe(release):
    """Post hoc sensitivity using the published 3.5 branch, never a partial panel."""
    _check(release["study"] == "release-v64-awm-main" and release["synthetic"] is False)
    data = release["models"]["gemini-3.5-flash-lite"]
    _check(data["complete"] is True and data["support"]["observed"] == 1024)
    primary = data["scientific"]["assigned"]
    _check(primary["writers"] == 32 and data["paired_inputs"]["histories"] == 32)
    totals = primary["changed_multi"]["versus_facts"]["procedure"]
    raw, stable, sole = [], [], []
    for w in WIDTHS:
        cell = primary["cells"][w + "-changed"]
        result = cell["versus_facts"]["procedure"]
        price = data["price_response"]["assigned"][w]
        compared = price["compared"]["procedure"]
        _check(cell["n"] == result["n"] == compared["total"] == 32)
        _check(result["to_old"] == result["optimal_to_old"] and result["from_old"] == 0)
        _check(cell["totals"]["procedure"]["old"] - cell["totals"]["facts"]["old"] == result["to_old"])
        _check(price["pattern_order"] == ["procedure", "awm_lm", "awm_rule"])
        raw.append(result["to_old"])
        stable.append(compared["harm"])
        sole.append(price["patterns"].get("100", 0))
    _check(totals["n"] == 96 and totals["to_old"] == totals["optimal_to_old"] == sum(raw))
    _check(totals["from_old"] == 0)
    freq = data["net_histograms"]["procedure"]
    delta = primary["wide_minus_two"]["procedure"]["counts"]
    _counts(freq, 7)
    _counts(delta, 5)
    _check(sum(freq) == 32 and sum(freq[:3]) == delta[0] == delta[4] == 0)
    matches = compatible(raw, freq[3:], delta[1:4])
    strict = nested(matches, stable)
    shared = nested(strict, sole)
    return dict(widths=list(WIDTHS), histories=32,
                old_against_best=dict(counts=raw, **_ranges(matches)),
                both_stable_best=dict(counts=stable, **_ranges(strict)),
                only_procedure_old=dict(counts=sole, **_ranges(shared)))
