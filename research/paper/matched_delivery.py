"""Check the v64 delivery intersections from public counts, without joining individuals.

For two materials, distinguish finding a low answer at each price from finding
one material that succeeded at both prices. Neither union is an executed policy.
"""

import json
from pathlib import Path

from research.paper.both_prices import FACTS, LM, N, RULE, SELF, SOURCE, WIDTHS, check

HERE = Path(__file__).resolve().parent
MULTI = N * len(WIDTHS)
QUOTES = 2 * (MULTI + N)
LOW, OLD = 22, 34  # repriced multi-solution orders only


def priced_intersection(cell, cross):
    """Fees where facts and self-writing were optimal before and both delivered after."""
    f, p = (cell["totals"][a] for a in (FACTS, SELF))
    pair = cell["versus_facts"][SELF]
    t = cross["compared"][SELF]
    check(cell["n"] == pair["n"] == t["total"] == N and not (f["absent"] or p["absent"]))
    check(p["optimal"] + p["old"] == p["delivered"] == N)
    check(p["price"] == LOW * p["optimal"] + OLD * p["old"])
    check(pair["joint"] == f["delivered"] and t["miss"] == N - pair["joint"])
    # All higher bills are B -> A. Every other unequal pair saves money
    # and is inside the original low/low screen, including intermediate fees.
    check(pair["old_to_optimal"] == t["benefit"] == 0)
    check(pair["optimal_to_old"] == pair["higher"] >= t["harm"] >= 0)
    middle = f["delivered"] - f["optimal"] - f["old"]
    check(pair["lower"] == t["other"] == middle >= 0)
    check(t["both_repeat"] == f["old"] and p["old"] == f["old"] + pair["higher"])
    joint = t["common_stable"] - t["miss"]
    check(joint == t["both_adjust"] + t["both_repeat"] + t["harm"] + middle)
    check(0 <= pair["higher"] - t["harm"] <= pair["joint"] - joint)
    change = pair["excess"] - (OLD - LOW) * (pair["higher"] - t["harm"])
    paid = LOW * joint + (OLD - LOW) * (t["harm"] + t["both_repeat"])
    savings = (OLD - LOW) * t["harm"] - change
    if middle:
        check(0 < savings < (OLD - LOW) * middle)
    else:
        check(savings == 0)
    check(LOW * joint <= paid - change <= OLD * joint)
    return dict(assigned=N, originally_low=t["common_stable"], delivered_after=pair["joint"],
                intersection=joint, both_low=t["both_adjust"], both_old=t["both_repeat"],
                low_to_old=t["harm"], old_to_low=t["benefit"], middle_to_low=middle,
                each_before=LOW * joint, facts_after=paid - change, self_after=paid,
                gap_inside=change, gap_joint=pair["excess"], gap_all=p["price"] - f["price"])


def matched_bills(cells, cross):
    widths = {w: priced_intersection(cells[w + "-changed"], cross[w]) for w in WIDTHS}
    total = {k: sum(row[k] for row in widths.values()) for k in widths["2"]}
    return {"widths": widths, "total": total}


def forced_coverage(cells):
    """The sole legal plan is optimal at either price. Use the actual joint counts."""
    coverage = {a: 0 for a in (SELF, LM, RULE)}
    coverage["awm_pair"] = 0
    for price in ("stable", "changed"):
        c = cells["1-" + price]
        check(c["n"] == N)
        for row in c["totals"].values():
            check(row["absent"] == 0 and row["delivered"] == row["optimal"] == row["old"])
        low = {a: row["optimal"] for a, row in c["totals"].items()}
        for arm, pair in c["versus_facts"].items():
            union = low[FACTS] + low[arm] - pair["joint"]
            check(max(low[arm], low[FACTS]) <= union <= N)
            coverage[arm] += union
        if low[RULE] == N:
            coverage["awm_pair"] += N
        else:
            # Here rule and facts have exactly the same set of deliveries.
            check(low[RULE] == low[FACTS] == c["versus_facts"][RULE]["joint"])
            coverage["awm_pair"] += low[LM] + low[RULE] - c["versus_facts"][LM]["joint"]
    return coverage


def dual_coverage(panel, arm):
    """Union with facts of the orders achieving both prices under one material."""
    rows = panel["arms"]
    ref, other = rows[FACTS], rows[arm]
    lo, hi = ref["both_confirmed"]
    check(lo == hi and ref["incomplete"] == 0)
    shared = other["versus_facts"]["both"]["shared_low"]
    out = [lo + n - shared for n in other["both_confirmed"]]
    check(lo <= out[0] <= out[1] <= panel["assigned"])
    return out


def check_stable_awm(panel, cross):
    """All stable deficits are disjoint, after accounting for one cross-price overlap."""
    for w, row in panel["widths"].items():
        arms = row["arms"]
        c = cross[w]
        deficits = sum(N - x["stable"]["low"] for x in arms.values())
        deficits += N - arms[FACTS]["changed"]["low"]
        excluded = N - c["shared_stable_facts_adjusted"]
        if w == "8":
            # The facts middle bill at the changed price is the unique possible
            # 'other' event. It survives the facts/rule screen but not facts/LM.
            b = arms[FACTS]["changed"]
            check(b["other"] == 1 and b["costly_old"] == 0)
            for a in (LM, RULE):
                m = arms[a]["changed"]
                check(m["other"] == m["costly_old"] == m["unknown"] == 0)
                check(arms[a]["versus_facts"]["changed"]["extra_confirmed"] == [2, 2])
            check(b["rejected"] == 1 and c["compared"][RULE]["other"] == 1)
            check(c["compared"][LM]["other"] == 0 and arms[LM]["stable"]["low"] == N - 1)
            deficits -= 1
        check(deficits == excluded)


def coverage35(panel, cells, cross, substitution):
    """At full coverage, misses can be counted exactly for each given price."""
    rows = panel["arms"]
    check(set(cross) == set(WIDTHS))
    check(panel["assigned"] == MULTI and len(cells) * N == QUOTES)
    check(all(r["incomplete"] == 0 for r in rows.values()))
    check_stable_awm(panel, cross)
    check(substitution["bounds"]["double_rejection"] == [0, 0])
    for w in WIDTHS:
        counts = substitution["widths"][w]["counts"]
        check(counts["screen"] == cross[w]["shared_stable_facts_adjusted"])
        check(substitution["widths"][w]["bounds"]["double_rejection"] == [0, 0])
        for a, row in panel["widths"][w]["arms"].items():
            for p in ("stable", "changed"):
                check(row[p]["low"] == cells[w + "-" + p]["totals"][a]["optimal"])
    for a in (LM, RULE):
        b = rows[a]["changed"]
        check(b["other"] == b["costly_old"] == 0)
    forced = forced_coverage(cells)
    out = {}
    for a in (SELF, LM, RULE):
        shared = sum(t["compared"][a]["common_stable"] for t in cross.values())
        stable = rows[FACTS]["stable"]["low"] + rows[a]["stable"]["low"] - shared
        changed = rows[FACTS]["changed"]["low"] + rows[a]["changed"]["low"]
        changed -= rows[a]["versus_facts"]["changed"]["shared_low"]
        delivered = sum(c["totals"][FACTS]["delivered"] + c["totals"][a]["delivered"]
                        - c["versus_facts"][a]["joint"] for c in cells.values())
        check(stable == MULTI and 0 <= changed <= MULTI)
        check(QUOTES >= delivered >= forced[a] + stable + changed)
        out[a] = [delivered, forced[a] + stable + changed, dual_coverage(panel, a)]

    # A double deficit across prices needs a changed AWM rejection outside
    # the common stable screen. In width 2, the one outside is already spent
    # on a facts-old answer, where rule succeeded at both prices.
    check(out[RULE][2] == [MULTI, MULTI])
    old = substitution["widths"]["2"]["counts"]
    check(old["joint_old"] == 1 and old["joint_old_low_lm"] == 0)
    two = panel["widths"]["2"]["arms"]
    check(two[FACTS]["changed"]["costly_old"] == 1)
    check(two[LM]["changed"]["rejected"] > 0)
    misses = sum(rows[a]["changed"]["rejected"] for a in (LM, RULE))
    inside = sum(t["patterns"].get("miss", 0) for t in cross.values())
    check(rows[SELF]["changed"]["rejected"] == 0)
    remaining = misses - inside - 1
    check(0 <= remaining <= panel["assigned"])
    total = forced["awm_pair"] + 2 * panel["assigned"]
    out["awm_pair"] = [total, total, [panel["assigned"] - remaining, panel["assigned"]]]
    return out


def coverage31(panel, partial):
    """A changed-price LM rejection and a stable rule deficit coincide in width 8."""
    check(panel["assigned"] == MULTI)
    out = {}
    for a in (SELF, LM, RULE):
        for price in ("stable", "changed"):
            c = partial["methods"][a]["by_setting"]["1-" + price]
            check(c["n"] == c["memory_optimal"] == c["memory_delivered"] == N)
        # The confirmed union already covers every job, even with the gaps.
        both = dual_coverage(panel, a)
        check(both == [MULTI, MULTI])
        out[a] = [QUOTES, QUOTES, both]
    overlap = 0
    for w, item in panel["widths"].items():
        rows = item["arms"]
        for a in (SELF, LM, RULE):
            for p in ("stable", "changed"):
                c = partial["methods"][a]["by_setting"][w + "-" + p]
                side = rows[a][p]
                check(c["n"] == N - side["unknown"] and c["memory_absent"] == 0)
                check(c["memory_optimal"] == side["low"])
                check(c["n"] - c["memory_delivered"] == side["rejected"])
                if c["n"] == N:
                    check(c["facts_optimal"] == rows[FACTS][p]["low"])
        for price in ("stable", "changed"):
            check(max(rows[a][price]["low"] for a in (LM, RULE)) == N)
        if w != "8":
            check(max(rows[a]["both_confirmed"][0] for a in (LM, RULE)) == N)
            continue
        # The LM rejection has facts low twice, since facts and LM cover
        # every order. It would count as 'miss' if rule were also low before.
        check(all(x["incomplete"] == 0 for x in rows.values()))
        check(rows[LM]["changed"]["rejected"] == 1 and rows[LM]["changed"]["low"] == N - 1)
        check(rows[LM]["stable"]["low"] == rows[SELF]["stable"]["low"] == N)
        check(partial["joint"]["patterns"]["miss"] == 0)
        overlap += rows[LM]["changed"]["rejected"]
    out["awm_pair"] = [QUOTES, QUOTES, [MULTI - overlap] * 2]
    return out


def calculate():
    main = json.loads((SOURCE / "main-aggregates.json").read_bytes())
    check(main["synthetic"] is False and main["study"] == "release-v64-awm-main")
    full = main["models"]["gemini-3.5-flash-lite"]
    partial = json.loads((SOURCE / "three-window-aggregates.json").read_bytes())
    panels = json.loads((HERE / "both-prices.json").read_bytes())
    sub = json.loads((HERE / "workflow-substitution.json").read_bytes())
    check(full["complete"] and partial["unknown"] == 2)
    for p in panels.values():
        check(set(p["widths"]) == set(WIDTHS) and p["assigned"] == MULTI)
    cells, cross = full["scientific"]["assigned"]["cells"], full["price_response"]["assigned"]
    return dict(bills35=matched_bills(cells, cross),
                columns=["any_delivery_of_256", "any_minimum_of_256", "same_material_both_of_96"],
                pairs35=coverage35(panels["gemini35"], cells, cross, sub),
                pairs31=coverage31(panels["gemini31"], partial))


if __name__ == "__main__":
    print(json.dumps(calculate(), indent=2, sort_keys=True))
