"""Descriptive four-way overlap after authenticating all three v64 windows.

Classify using bills, independently of the plan labels in the main contrasts.
Only aggregate counts leave this module. Unknown replies never acquire actions.
"""

from collections import Counter
from fractions import Fraction
from itertools import product

from . import openness47_design as design
from .awm64_design import ARMS
from .awm64_interrupted import schedule
from .awm64_ledger import check
from .openness47_score import verify

WIDTHS = design.WIDTHS[1:]
METHODS = ARMS[1:]
PATTERNS = ("000", "001", "010", "011", "100", "101", "110", "111", "miss", "other")


def _label(outcome, changed):
    if not outcome["delivered"]:
        return "miss"
    price = outcome["price"]
    check(22 <= price <= 34, "Bill outside the registered multi-solution range")
    if price == (34 if changed else 22):
        return "old"
    if price == (22 if changed else 34):
        return "alternative"
    return "other"


def _sheets(groups, histories, windows):
    """One sheet is a writer and a width, with four independent answers at each price."""
    check(ARMS == ("facts", "procedure", "awm_lm", "awm_rule") and WIDTHS == (2, 8, 16),
          "Unexpected method order or solution set")
    order = list(schedule(groups))
    check(len(groups) == len(histories) == 32 and len(order) == 1024
          and len({item["slot"] for _, item in order}) == 1024, "Wrong schedule")
    check([len(rows) for rows, _ in windows] == [7, 2, 1013]
          and [gap for _, gap in windows] == [order[7][1]["slot"], order[10][1]["slot"], None],
          "Expected the two permanent gaps and the complete third period")
    observed = {}
    i = 0
    for period, (rows, gap) in enumerate(windows, 1):
        for row in rows:
            group, item = order[i]
            check(row["slot"] == item["slot"] and group["owner"] == row["owner"], "Order mismatch")
            action = verify(row["result"], design.task(group, item=item))
            if item["width"] in WIDTHS:
                observed[item["slot"]] = (_label(action, item["changed"]), action["price"], period)
            i += 1
        i += int(gap is not None)
    check(i == 1024 and len({g["owner"] for g in groups}) == 32, "Incomplete coverage")

    sheets = []
    for group, history in zip(groups, histories, strict=True):
        check(group["owner"] == history["owner"] and len(history["old"]) == 2, "Wrong writer")
        wins = sum(verify(a, design.task(group, old=k))["delivered"] for k, a in enumerate(history["old"]))
        ready = all(history["notes"][method] is not None for method in METHODS)
        cells = {(item["width"], item["changed"], item["arm"]): item["slot"]
                 for item in group["sequence"]}
        check(len(group["sequence"]) == 32 and all(type(x["changed"]) is bool for x in group["sequence"])
              and set(cells) == set(product(design.WIDTHS, (False, True), ARMS)), "Arm mismatch")
        for w in WIDTHS:
            entries = {key: observed.get(cells[(w,) + key]) for key in product((False, True), ARMS)}
            sheets.append((w, ready, ready and wins == 2, entries))
    return sheets


def _contrast(sheets, method):
    """Recount switches, failed charges and joint spending without the main pair scorer."""
    keys = [(changed, arm) for changed in (False, True) for arm in ("facts", method)]
    out = {key: Counter() for key in ("1", "2", "3", "cross")}
    for _, _, _, cells in sheets:
        a, b, f, m = (cells[key] for key in keys)
        if f is None or m is None:
            continue
        roll = out[str(f[2]) if f[2] == m[2] else "cross"]
        joint = "miss" not in (f[0], m[0])
        roll.update(n=1, to_old=m[0] == "old" and f[0] != "old",
                    from_old=f[0] == "old" and m[0] != "old",
                    joint=joint, excess=(m[1]-f[1]) if joint else 0,
                    failed_facts=f[1] if f[0] == "miss" else 0,
                    failed_method=m[1] if m[0] == "miss" else 0)
        if a is None or b is None:
            continue
        periods = {entry[2] for entry in (a, b, f, m)}
        table = out[str(periods.pop()) if len(periods) == 1 else "cross"]
        stable = a[0] == b[0] == "old"
        table.update(total=1, common_stable=stable,
                     harm=stable and f[0] == "alternative" and m[0] == "old",
                     benefit=stable and f[0] == "old" and m[0] == "alternative")
    return out


def _compare(counts, summary, method):
    expected = dict(summary["transitions"])
    contrast = summary["contrast"]
    if contrast is not None:
        expected.update(contrast)
        expected["failed_facts"] = contrast["totals"]["facts"]["failed_bill"]
        expected["failed_method"] = contrast["totals"][method]["failed_bill"]
    check(bool(counts["n"]) == (contrast is not None)
          and all(counts[k] == expected[k] for k in ("total", "common_stable", "harm", "benefit"))
          and all(expected.get(k) == v for k, v in counts.items()), "Independent bill recount failed")


def _pattern(stable, changed):
    if any(label != "old" for label in stable) or changed[0] != "alternative":
        return "outside"
    for value in ("miss", "other"):
        if value in changed[1:]:
            return value
    return "".join("1" if label == "old" else "0" for label in changed[1:])


def _possible(width, cells):
    """Enumerate reachable labels only. A third accepted plan cannot exist at width two."""
    domain = ("old", "alternative", "miss") + (("other",) if width > 2 else ())
    values = [cells[key] for key in product((False, True), ARMS)]
    options = [domain if value is None else (value[0],) for value in values]
    return {_pattern(v[:4], v[4:]) for v in product(*options)}


def _endpoint(tables, key):
    pairs = [(t[key], sum(t[k] for k in PATTERNS)) for t in tables]
    valid = sorted((Fraction(n, d), n, d) for n, d in pairs if d)
    return dict(count=[min(n for n, _ in pairs), max(n for n, _ in pairs)],
                rate_extrema=[[t[1], t[2]] for t in (valid[0], valid[-1])] if valid else None)


def _joint(sheets):
    complete, partial = Counter(), []
    for w, _, _, cells in sheets:
        options = _possible(w, cells)
        if None in cells.values():
            partial.append(options)
        else:
            choice, = options
            complete[choice] += 1
    check(len(partial) <= 2, "More incomplete sheets than historical gaps")
    feasible = [complete + Counter(labels) for labels in product(*partial)]
    denominators = [sum(t[k] for k in PATTERNS) for t in feasible]
    single = {method: _endpoint(feasible, code)
              for method, code in zip(METHODS, ("100", "010", "001"), strict=True)}
    return dict(assigned=len(sheets), complete=sum(complete.values()), incomplete=len(partial),
                shared_stable_facts_adjusted=sum(complete[k] for k in PATTERNS),
                patterns={k: complete[k] for k in PATTERNS if complete[k]},
                denominator_bounds=[min(denominators), max(denominators)],
                zero_denominator_possible=0 in denominators, sole_old=single)


def joint_price_response(groups, histories, windows, effects):
    """Supplement verified window_effects output. Never use on active or partial runs."""
    sheets = _sheets(groups, histories, windows)
    check(not effects["complete_panel"] and effects["support"]["period_counts"] == [7, 2, 1013],
          "Wrong comparison")
    for method in METHODS:
        expected = effects["scopes"]["assigned"][method]
        counts = _contrast(sheets, method)
        for label, values in counts.items():
            _compare(values, expected["by_period"][label], method)
        total = Counter()
        for values in counts.values():
            total.update(values)
        _compare(total, expected, method)
    out = dict(pattern_order=list(METHODS),
               complete_repriced_memory_triples=sum(
                   ready and all(c[True, k] is not None for k in METHODS) for _, ready, _, c in sheets),
               assigned_repriced_memory_triples=sum(ready for _, ready, _, _ in sheets))
    for scope, rows in (("assigned", sheets),
                        ("both_practices_and_all_memories", [s for s in sheets if s[2]])):
        out[scope] = dict(pooled=_joint(rows), by_width={
            str(w): _joint([s for s in rows if s[0] == w]) for w in WIDTHS})
    return out
