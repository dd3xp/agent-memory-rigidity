"""Anonymous, descriptive v64 release for a verified three-window 3.1 closure.

No files, model adapters, or individual answers are inputs to this module.
The public arithmetic check is separate from authentication of the cold records.
"""

from fractions import Fraction
import json


METHODS = ("procedure", "awm_lm", "awm_rule")
CHANGED = ("2-changed", "8-changed", "16-changed")
SETTINGS = tuple(f"{w}-{mode}" for w in (1, 2, 8, 16) for mode in ("stable", "changed"))
PERIODS = ("1", "2", "3", "cross")
HOLE = {"procedure": "2-changed", "awm_lm": "16-stable", "awm_rule": None}
PAIR = ("n", "to_old", "from_old", "joint", "joint_to_old", "joint_from_old",
        "optimal_to_old", "old_to_optimal", "higher", "lower", "excess", "delivery_gain")
SIDE = ("old", "delivered", "optimal", "absent", "joint_bill", "failed_bill")
FOUR = ("total", "common_stable", "outside", "miss", "harm", "benefit", "both_adjust",
        "both_repeat", "other")
PATTERNS = ("000", "001", "010", "011", "100", "101", "110", "111", "miss", "other")


def _check(ok):
    if not ok:
        raise ValueError("Inconsistent v64 three-period summary")


def _numbers(source, fields):
    out = {key: source[key] for key in fields}
    _check(all(type(n) is int and (key in ("excess", "delivery_gain") or n >= 0)
               for key, n in out.items()))
    return out


def _vector(values, size=2):
    _check(type(values) is list and len(values) == size and all(type(i) is int for i in values))
    return list(values)


def _sum(rows):
    return {k: sum(row[k] for row in rows) for k in rows[0]}


def _flat(contrast, method):
    row = _numbers(contrast, PAIR)
    for key, name in (("facts", "facts"), (method, "memory")):
        side = _numbers(contrast["totals"][key], SIDE)
        row.update({name + "_" + k: v for k, v in side.items()})
    return row


def _cell(raw, setting, method):
    fields = PAIR + tuple(s + "_" + k for s in ("facts", "memory") for k in SIDE)
    r = _numbers(raw, fields)
    n, joint = r["n"], r["joint"]
    _check(n == 32 - (HOLE[method] == setting))
    multi_changed = setting in CHANGED
    solo = setting.startswith("1-")
    for side in ("facts_", "memory_"):
        d, old, opt = (r[side + k] for k in ("delivered", "old", "optimal"))
        failed = n - d - r[side + "absent"]
        _check(joint <= d <= n and failed >= 0 and old <= d and opt <= d)
        _check(20 * failed <= r[side + "failed_bill"] <= 36 * failed)
        _check(22 * joint <= r[side + "joint_bill"] <= 34 * joint)
        if multi_changed:
            _check(old + opt <= d)
            if setting == "2-changed":
                _check(old + opt == d)
        else:
            _check(old == opt)
        if solo:
            _check(old == d and r[side + "joint_bill"] ==
                   (34 if setting == "1-changed" else 22) * joint)
    _check(r["memory_old"] - r["facts_old"] == r["to_old"] - r["from_old"])
    _check(r["to_old"] + r["from_old"] <= n)
    _check(r["memory_delivered"] - r["facts_delivered"] == r["delivery_gain"])
    _check(r["facts_delivered"] + r["memory_delivered"] <= n + joint)
    _check(r["higher"] + r["lower"] <= joint and r["excess"] % 2 == 0)
    _check(r["joint_to_old"] + r["joint_from_old"] <= joint)
    _check(r["excess"] == r["memory_joint_bill"] - r["facts_joint_bill"])
    _check(2*r["higher"] - 12*r["lower"] <= r["excess"] <= 12*r["higher"] - 2*r["lower"])
    for side, switch, optimal, costly in (("memory_", "to_old", "optimal_to_old", "higher"),
                                          ("facts_", "from_old", "old_to_optimal", "lower")):
        paired = r["joint_" + switch]
        _check(r[optimal] <= paired <= r[switch] <= r[side + "old"])
        _check(r[switch] - paired <= r[side + "delivered"] - joint)
        if multi_changed:
            _check(paired <= r[costly])
        else:
            _check(r[optimal] == 0)
    if setting == "2-changed":
        _check(r["optimal_to_old"] == r["higher"] and r["old_to_optimal"] == r["lower"])
        _check(r["excess"] == 12 * (r["higher"] - r["lower"]))
    return r


def _split(r, four):
    # Only the final component requires both stable choices as well as both new choices.
    def partition(all_switches, paired, optimal, stable):
        _check(all_switches >= paired >= optimal >= stable >= 0)
        return dict(one_not_delivered=all_switches - paired,
                    other_delivered_but_not_best=paired - optimal,
                    stable_agreement_unestablished=optimal - stable,
                    stable_agreement=stable)

    a = partition(r["to_old"], r["joint_to_old"], r["optimal_to_old"], four["harm"])
    b = partition(r["from_old"], r["joint_from_old"], r["old_to_optimal"], four["benefit"])
    matched = 12 * (a["stable_agreement"] - b["stable_agreement"])
    unconfirmed = 12 * (a["stable_agreement_unestablished"] - b["stable_agreement_unestablished"])
    return dict(toward_old=a, away_from_old=b, stable_matched_bill=matched,
                stable_unconfirmed_bill=unconfirmed, remaining_joint_bill=r["excess"]-matched-unconfirmed)


def _cross_support(method):
    # Two early stable blocks have their changed counterparts in period three.
    # The two observed changed replies in period two share a period-three comparator.
    return dict(cross_pairs=int(method != "procedure"), cross_quartets=2 + (method == "awm_rule"))


def _method(raw, method):
    cells = {k: _cell(raw["by_setting"][k], k, method) for k in SETTINGS}
    main = _sum([cells[k] for k in CHANGED])
    four = _numbers(raw["transitions"], FOUR)
    _check(four["total"] == 96 - (HOLE[method] is not None))
    _check(four["total"] == four["outside"] + four["common_stable"])
    _check(four["common_stable"] == sum(four[k] for k in FOUR[3:]))
    _check(four["miss"] <= main["n"] - main["joint"])
    _check(four["common_stable"] - four["miss"] <= main["joint"])
    missing = 96 - main["n"]
    net = main["to_old"] - main["from_old"]
    lo, hi = _vector(raw["net_bounds"])
    _check(hi - lo == missing and lo <= net <= hi and -96 <= lo <= hi <= 96)
    writers = _numbers(raw["writers"], ("plus", "minus", "tied"))
    _check(sum(writers.values()) == 32 - missing)
    directions = {}
    for name in ("plus", "minus", "tie"):
        known = writers["tied" if name == "tie" else name]
        a, b = _vector(raw["direction_bounds"][name])
        _check(known <= a <= b <= known + missing)
        directions[name] = [a, b]
    _check(sum(x[0] for x in directions.values()) <= 32 <= sum(x[1] for x in directions.values()))
    _check(writers["plus"] - 3*writers["minus"] - 3*missing <= lo and
           hi <= 3*writers["plus"] - writers["minus"] + 3*missing)
    counts = _vector(raw["wide_minus_two_counts"], 5)
    _check(min(counts) >= 0 and sum(counts) == 32 - missing)
    paired_sum = sum(k * v for k, v in zip(range(-2, 3), counts, strict=True))
    # Only the TWO-solution contrast is incomplete. D16-D2 = 2*D16 + D8 - net.
    pivot = sum(c * (cells[k]["to_old"] - cells[k]["from_old"])
                for c, k in ((2, "16-changed"), (1, "8-changed")))
    wide = [pivot - hi, pivot - lo]
    _check(paired_sum - 2*missing <= wide[0] <= wide[1] <= paired_sum + 2*missing)
    return dict(by_setting=cells, changed_multi=main, transitions=four, cross_period=_cross_support(method),
                observed_net=net, registered_net=None if missing else net, net_bounds=[lo, hi],
                writers=writers, direction_bounds=directions, wide_minus_two_counts=counts,
                wide_minus_two_sum=paired_sum, wide_minus_two_bounds=wide,
                decomposition=_split(main, four))


def _overlap(data):
    n = _numbers(data, ("assigned", "complete", "incomplete", "shared_stable_facts_adjusted"))
    _check((n["assigned"], n["complete"], n["incomplete"]) == (96, 94, 2))
    common = n["shared_stable_facts_adjusted"]
    patterns = _numbers({k: data["patterns"].get(k, 0) for k in PATTERNS}, PATTERNS)
    _check(sum(patterns.values()) == common <= n["complete"])
    lo, hi = _vector(data["denominator_bounds"])
    _check(common <= lo <= hi <= common + n["incomplete"])
    _check(data["zero_denominator_possible"] is (lo == 0))
    singles = {}
    for method, pattern in zip(METHODS, ("100", "010", "001"), strict=True):
        single = data["sole_old"][method]
        a, b = _vector(single["count"])
        seen = patterns[pattern]
        _check(seen <= a <= b <= seen + hi - common and a - seen <= lo - common)
        extrema = single["rate_extrema"]
        if hi == 0:
            _check(extrema is None)
            rates = None
        else:
            _check(type(extrema) is list and len(extrema) == 2)
            rates = [_vector(x) for x in extrema]
            for num, den in rates:
                _check(a <= num <= b and lo <= den <= hi and den > 0)
                _check(num - seen <= den - common)
            _check(Fraction(*rates[0]) <= Fraction(*rates[1]))
        singles[method] = dict(count=[a, b], rate_extrema=rates)
    return dict(n, patterns=patterns, denominator_bounds=[lo, hi],
                zero_denominator_possible=lo == 0, sole_old=singles)


def _build(data):
    methods = {m: _method(data["methods"][m], m) for m in METHODS}
    # Each contrast shares the very same facts group except where a pair was lost.
    for setting in SETTINGS:
        for name in ("old", "delivered", "optimal", "absent", "failed_bill"):
            values = {methods[m]["by_setting"][setting]["facts_" + name]
                      for m in METHODS if HOLE[m] != setting}
            _check(len(values) == 1)
    overlap = _overlap(data["joint"])
    for i, method in enumerate(METHODS):
        proven = sum(overlap["patterns"][k] for k in PATTERNS[:8] if k[i] == "1")
        _check(proven <= methods[method]["transitions"]["harm"])
    ready = _numbers(data["memory_triples"], ("assigned", "complete"))
    _check(ready["assigned"] % 3 == 0 and ready["assigned"] <= 96
           and 0 <= ready["assigned"] - ready["complete"] <= 1 and ready["complete"] <= 95)
    return dict(protocol="v64-main31-three-periods", assigned=1024, observed=1022, unknown=2,
                complete_panel=False, period_counts=[7, 2, 1013],
                pattern_order=list(METHODS), methods=methods, joint=overlap, memory_triples=ready)


def verify_summary(summary):
    """Recompute all derived public fields and refuse non-whitelisted output."""
    def encode(obj):
        return json.dumps(obj, sort_keys=True, allow_nan=False)

    _check(encode(_build(summary)) == encode(summary))


def _verify_periods(row, census, main, four, method):
    totals = []
    parts = []
    for label in PERIODS:
        part = row["by_period"][label]
        tr = _numbers(part["transitions"], FOUR)
        parts.append(tr)
        for name, count in (("changed", part["n"]), ("stable_and_changed", tr["total"])):
            support = census[name]
            within = support["within_period"]
            expected = (support["cross_period"] if label == "cross" else
                        within.get(int(label), within.get(label, 0)))
            _check(count == expected)
        c = part["contrast"]
        _check((c is None) == (part["n"] == 0))
        if c is not None:
            _check(c["n"] == part["n"])
            totals.append(_flat(c, method))
    _check(_sum(parts) == four and _sum(totals) == main)
    for name, total in (("changed", main["n"]), ("stable_and_changed", four["total"])):
        support = census[name]
        _check(support["assigned"] == 96 and support["observed"] == support["ceiling"] == total
               and support["permanently_missing"] == 96 - total)
        _check(sum(support["within_period"].values()) + support["cross_period"] == total)
    return dict(cross_pairs=census["changed"]["cross_period"],
                cross_quartets=census["stable_and_changed"]["cross_period"])


def _extract(row, census, bounds, method):
    source = row["by_width"]
    cells = {k: _flat(source[k]["contrast"], method) for k in SETTINGS}
    _check(all(source[k]["assigned"] == 32 and source[k]["available"] == cells[k]["n"]
               for k in SETTINGS))
    for k in CHANGED:
        w = k.split("-")[0]
        coverage = bounds["coverage"][w]
        _check(coverage["changed_pairs"] == cells[k]["n"] and
               coverage["stable_changed_quartets"] == min(cells[k]["n"], cells[w+"-stable"]["n"]))
    sign = row["exploratory_wide_minus_two"]
    full = _method(dict(by_setting=cells, transitions=row["transitions"], net_bounds=bounds["net_bounds"],
                        writers=row["available_writer_directions"],
                        direction_bounds=bounds["writer_direction_bounds"],
                        wide_minus_two_counts=sign["counts"]), method)
    main, four = full["changed_multi"], full["transitions"]
    _check(main == _flat(row["contrast"], method))
    _check(row["writers"] == 32 and row["assigned"] == bounds["assigned"] == 96)
    _check(main["n"] == row["pairs"] == bounds["complete_pairs"])
    _check(row["complete_primary"] is (main["n"] == 96))
    _check(full["registered_net"] == bounds["registered_net"])
    _check(bounds["available_to_old"] == main["to_old"] and bounds["available_from_old"] == main["from_old"])
    _check(sign["histories"] == sum(sign["counts"]) == row["available_writer_directions"]["n"])
    _check([sign["negative"], sign["tied"], sign["positive"]] ==
           [sum(sign["counts"][:2]), sign["counts"][2], sum(sign["counts"][3:])])
    coverage = _verify_periods(row, census, main, four, method)
    return full, coverage


def public_summary(effects, joint):
    """Use only after the window and independent bill checks have both passed."""
    support = effects["support"]
    bounds = support["bounds"]
    _check(effects["complete_panel"] is False and support["period_counts"] == [7, 2, 1013])
    _check((bounds["observed"], bounds["unknown"], bounds["unopened"]) == (1022, 2, 0))
    _check(joint["pattern_order"] == list(METHODS))
    methods = {}
    for m in METHODS:
        row = effects["scopes"]["assigned"][m]
        methods[m], count = _extract(row, support["methods"][m], bounds["versus_facts"][m], m)
        _check(count == _cross_support(m))
    pooled, widths = joint["assigned"]["pooled"], joint["assigned"]["by_width"]
    for w in ("2", "8", "16"):
        _check(widths[w]["assigned"] == 32 and widths[w]["incomplete"] == int(w != "8")
               and widths[w]["complete"] + widths[w]["incomplete"] == 32)
    for k in ("assigned", "complete", "incomplete", "shared_stable_facts_adjusted"):
        _check(sum(widths[w][k] for w in ("2", "8", "16")) == pooled[k])
    for pattern in PATTERNS:
        _check(sum(widths[w]["patterns"].get(pattern, 0) for w in ("2", "8", "16")) ==
               pooled["patterns"].get(pattern, 0))
    ready = dict(assigned=joint["assigned_repriced_memory_triples"],
                 complete=joint["complete_repriced_memory_triples"])
    _check(ready["assigned"] == 3 * effects["scopes"]["joint_memory"]["procedure"]["writers"])
    out = _build(dict(methods=methods, joint=pooled, memory_triples=ready))
    verify_summary(out)
    return out
