"""Anonymous descriptive tables for the checked three-period v64 comparison."""

from itertools import combinations

from .awm64_window_public import HOLE, METHODS, verify_summary


WIDTHS = ("2", "8", "16")
PAIRS = tuple(combinations(WIDTHS, 2))
DIRECTIONS = ("harm", "benefit")
HISTORIES = 32


def _check(ok):
    if not ok:
        raise ValueError("Paper table disagrees with v64 aggregate support")


def _count(value):
    _check(type(value) is int and 0 <= value <= HISTORIES)
    return value


def _frequency(sizes, intersections, triple):
    """Invert the three-set counts, checking each exclusive region separately."""
    three = _count(triple)
    pairs = {p: _count(_count(intersections[p]) - three) for p in PAIRS}
    singles = [_count(_count(sizes[w]) - three - sum(x for p, x in pairs.items() if w in p))
               for w in WIDTHS]
    one, two = sum(singles), sum(pairs.values())
    return [_count(HISTORIES - one - two - three), one, two, three]


def _pair(view, left, right):
    pair = view["pairs"][f"{left}-{right}"]
    lcol, rcol = (view["widths"][w] for w in (left, right))
    common = _count(pair["common"])
    _check(common <= min(lcol["eligible"], rcol["eligible"]))
    result = dict(common=common)
    for d in DIRECTIONS:
        rec = pair[d]
        repeated, lost, gained, left_out, right_out = (
            _count(rec[k]) for k in ("repeat", "left_only", "right_only",
                                     "unmatched_left", "unmatched_right"))
        _check(repeated + lost + left_out == lcol[d] and repeated + gained + right_out == rcol[d])
        same, composition = gained - lost, right_out - left_out
        _check(same == rec["common_change"] and same + composition == rec["total_change"])
        result[d] = dict(repeated=repeated, left_only=lost, right_only=gained,
                         matched_change=same, composition=composition, total=same + composition)
    for earlier, later in (DIRECTIONS, DIRECTIONS[::-1]):
        k = f"{earlier}_to_{later}"
        result[k] = _count(pair[k])
        _check(result[k] <= min(result[earlier]["left_only"], result[later]["right_only"]))
    # Both signs are disjoint at a given width. The two reversals are counted twice.
    uses = sum(result[d][k] for d in DIRECTIONS for k in ("repeated", "left_only", "right_only"))
    _check(uses - result["harm_to_benefit"] - result["benefit_to_harm"] <= common)
    for side, col in (("left", lcol), ("right", rcol)):
        _check(sum(pair[d]["unmatched_" + side] for d in DIRECTIONS) <= col["eligible"] - common)
    return result


def _view(view, gap):
    cols, writers = view["widths"], view["writers"]
    pairs = {p: _pair(view, *p) for p in PAIRS}
    eligibility = _frequency({w: cols[w]["eligible"] for w in WIDTHS},
                             {p: row["common"] for p, row in pairs.items()}, writers["complete"])
    comparable = sum(eligibility[2:])
    _check(comparable == writers["comparable"])
    reversals = _count(writers["both_directions"])
    _check(reversals <= comparable)
    out = dict(eligible_width_counts=eligibility, comparable=comparable, both_directions=reversals,
               two_to_sixteen=pairs["2", "16"])
    for direction in DIRECTIONS:
        r = writers[direction]
        freq = _frequency({w: cols[w][direction] for w in WIDTHS},
                          {p: row[direction]["repeated"] for p, row in pairs.items()}, r["all_three"])
        repeat, events = sum(freq[2:]), 2 * freq[2] + 3 * freq[3]
        _check(reversals <= sum(freq[1:3]) and repeat <= comparable and freq[3] <= eligibility[3])
        _check(r["any_width"] == sum(freq[1:]) and r["repeat"] == repeat)
        _check(r["events"] == events + freq[1] and r["repeat_events"] == events)
        bounds = view["bounds"][direction]
        low, high = (_count(x) for x in bounds["repeat"])
        _check(low == repeat <= high <= repeat + gap)
        change = out["two_to_sixteen"][direction]["matched_change"]
        lo, hi = bounds["2-16"]["common_change"]
        _check(type(lo) is type(hi) is int and change - gap <= lo <= change <= hi <= change + gap)
        out[direction] = dict(observed_width_counts=freq, repeat=repeat, repeat_bounds=[low, high],
                              repeat_events=events, events=events + freq[1], matched_bounds=[lo, hi])
    _check(sum(out[d]["repeat"] for d in DIRECTIONS) <= comparable)
    _check(sum(sum(out[d]["observed_width_counts"][1:]) for d in DIRECTIONS) - reversals
           <= HISTORIES - eligibility[0])
    return out


def _method(method, contrasts, signed):
    raw, strict = signed["repriced"], signed["stable_best"]
    widths = {}
    for w in WIDTHS:
        cell = contrasts["by_setting"][w + "-changed"]
        cut = signed["excluded"][w]
        n, joint = cell["n"], cell["joint"]
        _check(cut["missing_changed"] == HISTORIES - n and cut["changed_miss"] == n - joint)
        _check(cut["incomplete_four"] == int(HOLE[method] in (w + "-stable", w + "-changed")))
        eligible = HISTORIES - cut["incomplete_four"] - _count(cut["outside"]) - _count(cut["miss"])
        a, b = raw["widths"][w], strict["widths"][w]
        _check((a["eligible"], a["harm"], a["benefit"]) ==
               (joint, cell["optimal_to_old"], cell["old_to_optimal"]))
        _check(b["eligible"] == eligible)
        for col in (a, b):
            _check(sum(_count(col[k]) for k in (*DIRECTIONS, "other")) == _count(col["eligible"]))
        _check(all(b[k] <= a[k] for k in (*DIRECTIONS, "other")))
        widths[w] = dict(observed=n, delivered=joint, harm=a["harm"], benefit=a["benefit"],
                         stable_best_delivered=eligible, stable_best_harm=b["harm"],
                         stable_best_benefit=b["benefit"])
    tr = contrasts["transitions"]
    for k in ("outside", "miss"):
        _check(tr[k] == sum(signed["excluded"][w][k] for w in WIDTHS))
    for d in DIRECTIONS:
        _check(tr[d] == sum(widths[w]["stable_best_" + d] for w in WIDTHS))
    main = contrasts["changed_multi"]
    bills = {k: main[k] for k in ("n", "joint", "higher", "lower", "excess", "facts_joint_bill",
                                   "memory_joint_bill", "facts_failed_bill", "memory_failed_bill",
                                   "facts_delivered", "memory_delivered", "to_old", "from_old")}
    bills["mean_difference"] = [main["excess"], main["joint"]] if main["joint"] else None
    return dict(widths=widths, repriced=_view(raw, 96 - main["n"]),
                stable_best=_view(strict, 96 - tr["total"]), bills=bills,
                net_bounds=contrasts["net_bounds"], observed_net=contrasts["observed_net"],
                wide_complete=sum(contrasts["wide_minus_two_counts"]),
                wide_sum=contrasts["wide_minus_two_sum"], wide_bounds=contrasts["wide_minus_two_bounds"])


def paper_tables(summary, overlap):
    """Pass only verified anonymous totals. Never forward input extensions."""
    verify_summary(summary)
    _check(overlap["protocol"] == "v64-main31-signed-overlap" and overlap["histories"] == HISTORIES)
    methods = {m: _method(m, summary["methods"][m], overlap["methods"][m]) for m in METHODS}
    return dict(protocol="v64-main31-paper-tables", histories=HISTORIES, assigned_per_method=96,
                observed=summary["observed"], unknown=summary["unknown"],
                four_arm_both_prices=summary["joint"]["complete"], methods=methods)
