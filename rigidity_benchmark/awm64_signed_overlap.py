"""Post-closure, descriptive v64 main31 overlap by experience, direction and width."""

from fractions import Fraction
from itertools import combinations, product

from .awm64_window_joint import WIDTHS, _sheets
from .awm64_window_public import HOLE, METHODS, verify_summary


DIRECTIONS = {"harm": 1, "benefit": -1}
PAIRS = tuple(combinations(range(3), 2))


def _check(ok):
    if not ok:
        raise ValueError("Signed comparison does not match the verified three-period panel")


def _sign(facts, memory):
    if "miss" in (facts, memory):
        return None
    if (facts, memory) == ("alternative", "old"):
        return 1
    if (facts, memory) == ("old", "alternative"):
        return -1
    return 0  # Includes an intermediate-price delivery, not necessarily equal cost.


def _options(cells, method, strict):
    """First value excludes an unknown. Other values exhaust its feasible contributions."""
    stable, prior = cells[False, "facts"], cells[False, method]
    facts, memory = cells[True, "facts"], cells[True, method]
    _check(stable is not None and facts is not None and (memory is not None or prior is not None))
    if strict and (stable[0] != "old" or (prior is not None and prior[0] != "old")):
        return (None,)
    if memory is None:  # Only possible at 2-changed. A failed delivery is feasible.
        values = (None, _sign(facts[0], "old"), _sign(facts[0], "alternative"))
    else:
        value = _sign(facts[0], memory[0])
        values = (None, value) if strict and prior is None else (value,)
    return tuple(dict.fromkeys(values))


def _pair(rows, i, j):
    both = [(r[i], r[j]) for r in rows if r[i] is not None and r[j] is not None]
    result = dict(common=len(both), harm_to_benefit=both.count((1, -1)),
                  benefit_to_harm=both.count((-1, 1)))
    for key, sign in DIRECTIONS.items():
        repeat = both.count((sign, sign))
        left = sum(a == sign for a, _ in both) - repeat
        right = sum(b == sign for _, b in both) - repeat
        excluded_left = sum(r[i] == sign and r[j] is None for r in rows)
        excluded_right = sum(r[j] == sign and r[i] is None for r in rows)
        difference = sum((r[j] == sign) - (r[i] == sign) for r in rows)
        _check(difference == right - left + excluded_right - excluded_left)
        result[key] = dict(repeat=repeat, left_only=left, right_only=right,
                           unmatched_left=excluded_left, unmatched_right=excluded_right,
                           common_change=right-left, total_change=difference)
    return result


def _describe(rows):
    widths = {}
    for i, w in enumerate(WIDTHS):
        col = [r[i] for r in rows]
        widths[str(w)] = dict(eligible=len(col)-col.count(None), harm=col.count(1),
                              benefit=col.count(-1), other=col.count(0))
    writers = dict(comparable=sum(r.count(None) <= 1 for r in rows),
                   complete=sum(None not in r for r in rows),
                   both_directions=sum(1 in r and -1 in r for r in rows))
    for key, sign in DIRECTIONS.items():
        counts = [r.count(sign) for r in rows]
        writers[key] = dict(any_width=sum(n > 0 for n in counts), repeat=sum(n >= 2 for n in counts),
                            all_three=counts.count(3), events=sum(counts),
                            repeat_events=sum(n for n in counts if n >= 2))
    pairs = {f"{WIDTHS[i]}-{WIDTHS[j]}": _pair(rows, i, j) for i, j in PAIRS}
    return dict(widths=widths, writers=writers, pairs=pairs)


def _rate(pairs):
    """Keep the actual numerator and denominator at each attained extreme."""
    possible = [(n, d) for n, d in pairs if d]
    rates = sorted(possible, key=lambda nd: Fraction(*nd))
    return dict(low=list(rates[0]) if rates else None, high=list(rates[-1]) if rates else None,
                zero_denominator_possible=len(possible) < len(pairs))


def _ranges(variants):
    out = {}
    for key in DIRECTIONS:
        writers = [v["writers"] for v in variants]
        numbers = [r[key]["repeat"] for r in writers]
        result = dict(repeat=[min(numbers), max(numbers)],
                      repeat_rate=_rate([(n, r["comparable"]) for n, r in zip(numbers, writers, strict=True)]))
        for pair in variants[0]["pairs"]:
            steps = [v["pairs"][pair][key] for v in variants]
            delta = [s["common_change"] for s in steps]
            result[pair] = dict(common_change=[min(delta), max(delta)],
                                recurrence=_rate([(s["repeat"], s["repeat"]+s["left_only"]) for s in steps]))
        out[key] = result
    return out


def _view(sheets, method, strict):
    options = [_options(cells, method, strict) for _, _, _, cells in sheets]
    _check(sum(len(x) > 1 for x in options) <= 1)
    variants = [_describe([seq[i:i+3] for i in range(0, len(seq), 3)]) for seq in product(*options)]
    return dict(**variants[0], bounds=_ranges(variants))


def _check_price(group, changed, method, expected):
    paired = [(c[changed, "facts"], c[changed, method]) for c in group if c[changed, method] is not None]
    joint = [(f, m) for f, m in paired if "miss" not in (f[0], m[0])]
    bills = [m[1]-f[1] for f, m in joint]
    totals = dict(n=len(paired), joint=len(joint), excess=sum(bills),
                  higher=sum(b > 0 for b in bills), lower=sum(b < 0 for b in bills))
    for i, arm in enumerate(("facts", "memory")):
        totals[arm+"_delivered"] = sum(p[i][0] != "miss" for p in paired)
        totals[arm+"_old"] = sum(p[i][0] == "old" for p in paired)
        totals[arm+"_joint_bill"] = sum(p[i][1] for p in joint)
        totals[arm+"_failed_bill"] = sum(p[i][1] for p in paired if p[i][0] == "miss")
    if changed:
        totals.update(optimal_to_old=bills.count(12), old_to_optimal=bills.count(-12))
    _check(all(expected[k] == v for k, v in totals.items()))
    return totals


def _reconcile(sheets, method, main, repriced, stable_best):
    gaps, support = [], {}
    for w in WIDTHS:
        group = [cells for width, _, _, cells in sheets if width == w]
        for changed, label in ((False, "stable"), (True, "changed")):
            gaps.extend(f"{w}-{label}" for c in group if c[changed, method] is None)
        _check_price(group, False, method, main["by_setting"][f"{w}-stable"])
        price = _check_price(group, True, method, main["by_setting"][f"{w}-changed"])
        col = repriced["widths"][str(w)]
        _check((col["eligible"], col["harm"], col["benefit"]) ==
               (price["joint"], price["optimal_to_old"], price["old_to_optimal"]))
        full = [c for c in group if all(c[p, method] is not None for p in (False, True))]
        common = [c for c in full if all(c[False, a][0] == "old" for a in ("facts", method))]
        support[str(w)] = dict(missing_changed=len(group)-price["n"], changed_miss=price["n"]-price["joint"],
                               incomplete_four=len(group)-len(full), outside=len(full)-len(common),
                               miss=len(common)-stable_best["widths"][str(w)]["eligible"])
    _check(gaps == ([HOLE[method]] if HOLE[method] else []))
    four = main["transitions"]
    _check(four["total"] == len(sheets)-sum(r["incomplete_four"] for r in support.values()))
    for k in ("outside", "miss"):
        _check(four[k] == sum(r[k] for r in support.values()))
    for k in DIRECTIONS:
        _check(four[k] == stable_best["writers"][k]["events"])
    return support


def signed_overlap(groups, histories, windows, summary):
    """Only after custody, settlement, joint validation and anonymous summary checks."""
    verify_summary(summary)
    sheets = _sheets(groups, histories, windows)
    _check(tuple(s[0] for s in sheets) == WIDTHS * 32)
    methods = {}
    for method in METHODS:
        repriced = _view(sheets, method, False)
        stable_best = _view(sheets, method, True)
        support = _reconcile(sheets, method, summary["methods"][method], repriced, stable_best)
        methods[method] = dict(excluded=support, repriced=repriced, stable_best=stable_best)
    return dict(protocol="v64-main31-signed-overlap", histories=32, methods=methods)
