"""Bound paired substitutions using only the released v64 count tables.

Rows are counts of answer categories. No row is a job or a history.
"""

from itertools import product
import json
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "benchmark-results" / "release-v64-awm-main"
F, P, LM, RULE = "facts", "procedure", "awm_lm", "awm_rule"
WIDTHS = ("2", "8", "16")


def check(ok):
    if not ok:
        raise ValueError("Incompatible v64 aggregate counts")


def miss_groups(n, lm, rule):
    """All two-set tables, in order: both low, LM alone missed, rule alone, both."""
    for shared in range(max(0, lm + rule - n), min(lm, rule) + 1):
        yield n - lm - rule + shared, lm - shared, rule - shared, shared


def allocate(counts, n, both_low=None):
    """Select n cases from four frequency bins, optionally fixing the first bin."""
    for left, right, shared in product(*(range(x + 1) for x in counts[1:])):
        low = n - left - right - shared
        if 0 <= low <= counts[0] and (both_low is None or low == both_low):
            yield low, left, right, shared


def screened_cap(full, qualified, arm):
    """A strict-screen rejection is also a pairwise miss for that arm.

    In the practice-qualified subset, it consumes one screened miss.
    Outside the subset, it consumes one of the remaining pairwise misses.
    """
    pair = full["compared"][arm]["miss"]
    cap = min(pair, full["patterns"].get("miss", 0))
    if qualified is None:
        return cap
    core = qualified["compared"][arm]["miss"]
    screened = qualified["patterns"].get("miss", 0)
    check(0 <= core <= pair and 0 <= screened <= full["patterns"].get("miss", 0))
    return min(cap, screened + pair - core)


def facts_low_cases(full, qualified, low, harms, lm, rule):
    """Partition facts-low orders by the four-way stable-price screen.

    '100' fixes the count of costly switches with *both* alternatives low
    inside the screen. Remaining screened switches must lie in 'miss'.
    """
    t = full["shared_stable_facts_adjusted"]
    pair = full["compared"][P]["harm"]
    patterns = full["patterns"]
    isolated, misses = patterns.get("100", 0), patterns.get("miss", 0)
    check(full["pattern_order"] == [P, LM, RULE])
    check(set(patterns) <= {"100", "000", "miss"} and sum(patterns.values()) == t)
    check(0 <= isolated <= pair <= harms <= low and isolated <= t <= low)
    caps = [min(n, screened_cap(full, qualified, a)) for a, n in [(LM, lm), (RULE, rule)]]
    for m, r in product(*(range(x + 1) for x in caps)):
        for inside in miss_groups(t, m, r):
            if sum(inside[1:]) != misses:
                continue
            for outside in miss_groups(low - t, lm - m, rule - r):
                # Pairwise price screen includes the four-way screen.
                for kept in range(isolated, min(pair, isolated + misses) + 1):
                    for x in allocate(inside, kept, isolated):
                        for y in allocate(outside, harms - kept):
                            both, left, right, neither = [a + b for a, b in zip(x, y)]
                            yield {
                                "harm_in_screen": kept,
                                "harm_missing_in_screen": kept - isolated,
                                "harm_outside_screen": harms - kept,
                                "harm_low_lm": both + right,
                                "harm_low_rule": both + left,
                                "harm_low_both": both,
                                "harm_low_either": harms - neither,
                                "joint_low_lost_lm": lm - left - neither,
                                "joint_low_lost_rule": rule - right - neither,
                                "joint_low_lost_both": inside[3] + outside[3] - neither,
                                "double_rejection": inside[3] + outside[3],
                            }


def margins(cell, cross):
    """Account for all AWM rejections outside the facts-low pool first."""
    n, totals, pairs = cell["n"], cell["totals"], cell["versus_facts"]
    check(n == 32 and set(totals) == {F, P, LM, RULE})
    for row in totals.values():
        check(row["absent"] == 0 and 0 <= row["old"] <= row["delivered"] <= n)
        check(0 <= row["optimal"] <= row["delivered"] - row["old"])
    f, p, pair = totals[F], totals[P], pairs[P]
    check(p["delivered"] == p["optimal"] + p["old"] == n)
    # Every old choice by facts also occurs with the workflow.
    harm = pair["optimal_to_old"]
    check(pair["old_to_optimal"] == 0 and p["old"] == harm + f["old"])
    check(pair["joint"] == f["delivered"] and pair["to_old"] == harm)
    check(all(x["total"] == n for x in cross["compared"].values()))
    middle = f["delivered"] - f["optimal"] - f["old"]
    out = {
        "orders": n, "harm": harm, "joint_low": f["optimal"] - harm,
        "joint_old": f["old"], "facts_other": middle, "facts_rejected": n - f["delivered"],
        "pair_screen_harm": cross["compared"][P]["harm"],
        "screen": cross["shared_stable_facts_adjusted"],
        "isolated": cross["patterns"]["100"],
    }
    check(p["optimal"] == out["joint_low"] + out["facts_other"] + out["facts_rejected"])
    for key, arm in [("lm", LM), ("rule", RULE)]:
        a, compare = totals[arm], pairs[arm]
        check(a["optimal"] == a["delivered"] and a["old"] == 0)
        check(0 <= compare["joint"] <= min(f["delivered"], a["delivered"]))
        # An accepted AWM answer is always cheapest on these changed-price cells.
        on_reject = a["delivered"] - compare["joint"]
        on_old = compare["old_to_optimal"]
        on_middle = compare["lower"] - on_old
        check(on_reject == out["facts_rejected"] and on_middle == middle)
        check(0 <= on_old <= f["old"])
        missed = f["optimal"] - (compare["joint"] - on_middle - on_old)
        check(0 <= missed <= f["optimal"])
        out["facts_low_missed_" + key] = missed
        out["joint_old_low_" + key] = on_old
        out["all_low_" + key] = a["optimal"]
    # Here at least one AWM delivers on every common old choice.
    check(max(out["joint_old_low_lm"], out["joint_old_low_rule"]) == f["old"])
    return out


def analyze_width(cell, full, qualified):
    for table in (full, qualified):
        if table is None:
            continue
        for arm in (P, LM, RULE):
            counts = table["compared"][arm]
            check(counts["total"] == counts["outside"] + counts["common_stable"])
            check(counts["common_stable"] >= table["shared_stable_facts_adjusted"])
        check(table["shared_stable_facts_adjusted"] == sum(table["patterns"].values()))
    fixed = margins(cell, full)
    cases = list(facts_low_cases(
        full, qualified, fixed["harm"] + fixed["joint_low"], fixed["harm"],
        fixed["facts_low_missed_lm"], fixed["facts_low_missed_rule"]))
    check(cases)
    for row in cases:
        for key in ("lm", "rule"):
            row["old_low_" + key] = row["harm_low_" + key] + fixed["joint_old_low_" + key]
            check(fixed["all_low_" + key] == row["old_low_" + key] + fixed["joint_low"]
                  - row["joint_low_lost_" + key] + fixed["facts_other"] + fixed["facts_rejected"])
    return {"counts": fixed,
            "bounds": {k: [min(c[k] for c in cases), max(c[k] for c in cases)] for k in cases[0]}}


def describe(branch, *, use_practice_counts=True):
    check(branch["complete"] is True)
    cells = branch["scientific"]["assigned"]["cells"]
    data = branch["price_response"]
    core = data["both_practices_and_all_memories"] if use_practice_counts else {}
    by_width = {
        w: analyze_width(cells[w + "-changed"], data["assigned"][w],
                         core[w] if use_practice_counts else None)
        for w in WIDTHS
    }
    summed = {k: sum(t["counts"][k] for t in by_width.values()) for k in by_width["2"]["counts"]}
    ranges = {k: [sum(t["bounds"][k][i] for t in by_width.values()) for i in (0, 1)]
              for k in by_width["2"]["bounds"]}
    return {"counts": summed, "bounds": ranges, "widths": by_width}


def build():
    data = json.loads((SOURCE / "main-aggregates.json").read_bytes())
    branch = data["models"]["gemini-3.5-flash-lite"]
    result = describe(branch)
    base = describe(branch, use_practice_counts=False)
    result["bounds_without_practice_subtotals"] = base["bounds"]
    return result


if __name__ == "__main__":
    print(json.dumps(build(), sort_keys=True, indent=2))
