"""Internal grouped review from verified outcomes. No request logs or identifiers are exported."""
from collections import Counter
from itertools import product

from . import pick52_score as score
from . import pick52_pairs as pairs
from . import pick52_reach as reach
from . import pick52_rescore as rescore


def check(condition):
    if not condition:
        raise ValueError("Paired counts do not reconcile")


def summarize_pairs(cases, changed, closed):
    out = dict(n=len(cases), joint=0, neither=0, joint_price_sum=0, joint_same_fee=0)
    for name, other in (score.ARMS, score.ARMS[::-1]):
        totals = Counter()
        for p in cases:
            a, b = p[name], p[other]
            joint = score.joint(p)
            fee = a["delivered_work"] - b["delivered_work"]
            alt = int(a["old"] and b["delivered"] and not b["old"])
            miss = int(a["old"] and not b["delivered"])
            check(not alt or (not closed and fee != 0 and (fee > 0) == changed))
            totals.update(a)
            totals.update(old_vs_other=alt, old_vs_miss=miss, old_vs_other_work=alt*abs(fee),
                          lower_price=int(joint and fee < 0), only_success=int(a["delivered"] and not b["delivered"]))
            if name == "procedure":
                out["joint"] += int(joint)
                out["joint_price_sum"] += fee if joint else 0
                out["joint_same_fee"] += int(joint and fee == 0)
                out["neither"] += int(not a["delivered"] and not b["delivered"])
        out[name] = dict(totals)
    p, f = out["procedure"], out["facts"]
    out["old_gap"] = p["old"]-f["old"]
    out["gap_other"] = p["old_vs_other"]-f["old_vs_other"]
    out["gap_miss"] = p["old_vs_miss"]-f["old_vs_miss"]
    if not out["joint"]:
        out["joint_price_sum"] = None
    verify_counts(out, changed, closed)
    return out


def verify_counts(cell, changed, closed):
    n, joint = cell["n"], cell["joint"]
    p, f = (cell[k] for k in score.ARMS)
    check(n > 0 and p["only_success"]+f["only_success"]+cell["neither"]+joint == n)
    check(p["lower_price"]+f["lower_price"]+cell["joint_same_fee"] == joint)
    check(cell["old_gap"] == p["old"]-f["old"] == cell["gap_other"]+cell["gap_miss"])
    check(cell["gap_other"] == p["old_vs_other"]-f["old_vs_other"])
    check(cell["gap_miss"] == p["old_vs_miss"]-f["old_vs_miss"])
    check((cell["joint_price_sum"] is None) == (joint == 0))
    if joint:
        check(-12*joint <= cell["joint_price_sum"] <= 12*joint)
    for a, b in ((p, f), (f, p)):
        check(all(type(v) is int and v >= 0 for v in a.values()))
        check(a["delivered"] == joint+a["only_success"] == a["old"]+a["local_other"]+a["remote"])
        check(a["delivered"]+a["rejected"]+a["absent"] == n)
        check(a["old_vs_miss"] <= a["only_success"])
        check(a["old_vs_other"] <= (b if changed else a)["lower_price"])
        check(a["old_vs_other"]+a["old_vs_miss"] <= a["old"])
        check(2*a["old_vs_other"] <= a["old_vs_other_work"] <= 12*a["old_vs_other"])
        check(12*a["rejected"] <= a["failure_work"] <= 24*a["rejected"])
        best = 24 if changed and closed else 12
        check(a["delivered_work"] == best*a["delivered"]+a["excess"])
        check(a["delivered_work"] <= 24*a["delivered"])
        if closed:
            check(a["delivered"] == a["old"] == a["optimal"] and a["excess"] == 0)
        elif changed:
            check(a["optimal"] == a["remote_optimal"] <= a["remote"])
        else:
            check(a["optimal"] == a["old"] and a["remote_optimal"] == 0)


def review(plan, report, registered):
    check(score.summarize(plan, report) == registered)
    data = score.panels(plan, report)
    n = len(data)
    if not n:
        return dict(admissions=0, pairs=0, gate=None)
    counts = []
    for changed in (False, True):
        for widths, many in [((1,), None), (score.OPEN, False), (score.OPEN, True)]:
            placements = (False, True) if many is None else (many,)
            cases = [p[w, changed, m] for p in data for w in widths for m in placements]
            stats = summarize_pairs(cases, changed, widths == (1,))
            counts.append(dict(changed=changed, many=many, widths=list(widths), **stats))
    check(sum(c["n"] for c in counts) == registered["pairs"])
    check(sum(c["joint"] for c in counts if c["changed"] and c["many"] is not None) == registered["matched"])

    expanded = reach.tally(plan, report)
    decomposition = rescore.expand(plan, report)
    relations = pairs.paired(plan, report)
    reach_by_arm = {}
    for arm in score.ARMS:
        reach_by_arm[arm] = sum(any(p[w, True, m][arm]["remote"] for w in score.WIDE
                                    for m in (False, True)) for p in data)
    check(registered["coverage"] <= min(reach_by_arm.values()))
    check(sum(r["remote"] for r in expanded if r["changed"]) == registered["remote"])
    for arm in score.ARMS:
        gap = sum((1 if r["many"] else -1)*r["remote_optimal"] for r in expanded
                  if r["arm"] == arm and r["changed"])
        check(gap == registered["shifts"][arm])
    for changed, many in product((False, True), repeat=2):
        target = next(c for c in registered["slopes"] if c["changed"] == changed and c["many"] == many)
        total = next(c for c in counts if c["changed"] == changed and c["many"] == many)
        selected = [r for r in relations if r["changed"] == changed and r["many"] == many]
        diffs = [selected[0]["old_gap_start"]]+[r["old_gap_end"] for r in selected]
        check(diffs == target["totals"] and total["old_gap"] == sum(diffs))
        check(target["adjacent"] == [r["old_gap_end"]-r["old_gap_start"] for r in selected])
        check(target["numerator"] == sum(x*y for x,y in zip((3, 4, 3), target["adjacent"], strict=True)))
        check(target["denominator"] == 10*n)
        for arm in score.ARMS:
            metric = arm+"_vs_other"
            observed = selected[0]["events"][metric]["start"]+sum(r["events"][metric]["end"] for r in selected)
            check(total[arm]["old_vs_other"] == observed)
    return dict(admissions=n, pairs=registered["pairs"], gate=registered["gate"], reach_by_arm=reach_by_arm,
                registered_groups=counts, first_feasible=expanded, rescored=decomposition, paired_changes=relations)
