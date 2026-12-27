"""Validate the grouped v57 accounting without any answer or author records.

Recompute contrast numerators, endpoints and gates. For changed open menus,
recover cheaper-than-old first transfers from regret even when the final order
was rejected. Cross-history sign counts are checked for bounds, not recovered.
"""

from itertools import product
import json
from pathlib import Path


ARMS = ("procedure", "facts")
LABELS = ("old", "vs_cheaper", "paid_old")
AXES = {"methods": (0, 1, 2, 3), "cheaper": (0, 2, 1, 3)}
MAIN = tuple(product((8, 16), (3, 5)))
MENUS = {(m, k, 20) for m, k in MAIN} | {(1, 0, 1), (8, 3, 28)}
FIELDS = set(("valid old delivered stale missing_dispatch missing_fix invalid_dispatch invalid_fix "
              "wrong_fix best_route regret optimal work failed_work vs_cheaper paid_old "
              "stale_vs_success lower only joint_work joint_regret").split())


def check(condition):
    if not condition:
        raise ValueError("Inconsistent relay aggregates")


def count(x):
    return type(x) is int and x >= 0


def cheaper(a):
    """Use on changed open cells only. Repairs cost 2, 4, 6 (old) or 8."""
    rest = a["valid"]-a["old"]-a["best_route"]
    # Each of the remaining moves has regret 2 or 6 relative to the best.
    far, extra = divmod(a["regret"]-4*a["old"]-2*rest, 4)
    check(not extra and 0 <= far <= rest)
    return a["valid"]-a["old"]-far


def arm(a, n, changed, forced, joint):
    check(set(a) == FIELDS and all(count(x) for x in a.values()))
    v, ok, old = a["valid"], a["delivered"], a["old"]
    check(v+a["missing_dispatch"]+a["invalid_dispatch"] == n)
    check(ok+a["missing_fix"]+a["invalid_fix"]+a["wrong_fix"] == v)
    check(old <= v and a["stale"] <= min(old, a["wrong_fix"]))
    check(a["optimal"] <= ok == joint+a["only"])
    check(a["only"] <= ok <= v)
    check(a["optimal"] <= a["best_route"] <= v and a["best_route"]-a["optimal"] <= v-ok)
    check(a["stale_vs_success"] <= a["stale"])
    check(a["paid_old"] <= min(joint, a["vs_cheaper"]))
    check(a["vs_cheaper"] <= old)
    # A rejected but well-formed correction still costs its number of boxes.
    other = a["wrong_fix"]-a["stale"]
    check(0 <= a["failed_work"]-2*(v-ok)-2*a["stale"] <= 12*other)
    if forced:
        check(a["best_route"] == old == v and a["regret"] == 0 and a["optimal"] == ok)
    if not changed:
        check(a["best_route"] == old and a["stale"] == 0)
    if not changed or forced:
        check(a["vs_cheaper"] == 0)
    base = 8 if forced and changed else 4
    check(a["joint_work"] == base*joint+a["joint_regret"])
    delivered_loss = a["work"]-base*ok
    check(a["joint_regret"] <= delivered_loss <= a["regret"])
    check(0 <= delivered_loss-a["joint_regret"] <= 6*a["only"])
    check(2*(ok-a["optimal"]) <= delivered_loss <= 6*(ok-a["optimal"]))
    misses = (v-ok)-(a["best_route"]-a["optimal"])
    check(2*misses <= a["regret"]-delivered_loss <= 6*misses)
    check(2*(v-a["best_route"]) <= a["regret"] <= 6*(v-a["best_route"]))
    if changed and not forced:
        check(cheaper(a) >= a["best_route"])
        check(a["regret"]-delivered_loss >= 4*a["stale"])
    check(all(a[k] % 2 == 0 for k in ("regret", "work", "joint_regret")))


def verify_cell(r, n):
    check(set(r) == set("methods cheaper layout entries changed n procedure facts joint neither ties paid_gap".split()))
    check(all(count(r[k]) for k in "n methods cheaper layout entries joint neither ties".split()))
    check(r["n"] == n and type(r["changed"]) is bool)
    check(r["cheaper"] == (r["layout"] if r["changed"] else 0))
    p, f, j = r["procedure"], r["facts"], r["joint"]
    for a in (p, f):
        arm(a, n, r["changed"], r["entries"] == 1, j)
    check(j+p["only"]+f["only"]+r["neither"] == n)
    check(p["lower"]+f["lower"]+r["ties"] == j)
    for a, b in ((p, f), (f, p)):
        check(a["stale_vs_success"] <= b["only"])
        check(a["paid_old"] <= b["lower"])
        if r["cheaper"]:
            better = cheaper(b)
            check(max(0, a["old"]+better-n) <= a["vs_cheaper"] <= better)
            check(a["vs_cheaper"]-a["paid_old"] <= n-j)
    gap = p["joint_work"]-f["joint_work"]
    check(gap == p["joint_regret"]-f["joint_regret"])
    check(r["paid_gap"] is None if not j else type(r["paid_gap"]) is int and r["paid_gap"] == gap)
    check(2*f["lower"]-6*p["lower"] <= gap <= 6*f["lower"]-2*p["lower"])
    if r["entries"] == 1:
        check(r["ties"] == j)


def contrast(z, cells, name, order, n):
    check(set(z) == set("numerator denominator fixed endpoints positive tied negative rising".split()))
    check(all(type(value) is int for value in (z["numerator"], z["denominator"], *z["fixed"], *z["endpoints"])))
    vals = [r["procedure"][name]-r["facts"][name] for r in cells]
    a, b, c, d = (vals[i] for i in order)
    total = (c+d)-(a+b)
    check(z["numerator"] == total and z["denominator"] == 2*n)
    check(z["fixed"] == [c-a, d-b] and z["endpoints"] == [a+b, c+d])
    pos, eq, neg = (z[k] for k in ("positive", "tied", "negative"))
    check(all(count(x) for x in (pos, eq, neg)) and pos+eq+neg == n)
    check(pos-4*neg <= total <= 4*pos-neg)
    check(z["rising"] is (pos >= 2 and c >= a and d >= b and total > 0 and c+d > 0))


def compare(cells, t, n):
    check(set(t) == set("changed complete discordant axes".split()))
    complete = all(r[a]["valid"] == n for r in cells for a in ARMS)
    check(complete is t["complete"] and count(t["discordant"]))
    upper = 0
    for r in cells:
        p, f = r["procedure"], r["facts"]
        old = p["old"]+f["old"]
        upper += min(old, 2*n-old)
        check(t["discordant"] >= max(abs(p["old"]-f["old"]), p["vs_cheaper"]+f["vs_cheaper"]))
    check(t["discordant"] <= min(upper, n))
    check(len(t["axes"]) == 2 and {z["axis"] for z in t["axes"]} == set(AXES))
    for z in t["axes"]:
        check(set(z) == {"axis", "forward", *LABELS})
        for name in LABELS:
            v = z[name]
            contrast(v, cells, name, AXES[z["axis"]], n)
            check(v["positive"]+v["negative"] <= t["discordant"])
        check(z["forward"] is (t["changed"] and complete and z["old"]["rising"] and z["vs_cheaper"]["rising"]))


def verify(x):
    check(set(x) == set("admissions pairs training estimate cells comparisons retire".split()))
    n, old = x["admissions"], x["training"]
    check(count(n) and n in (2, 3) and count(x["pairs"]) and x["pairs"] == 12*n and x["estimate"] is True)
    check(set(old) == set("practice delivered notes old_successes".split()))
    check(all(count(v) for v in old.values()) and old["practice"] == 6)
    check(n <= old["notes"] <= 3 and n <= old["old_successes"] <= old["delivered"] <= 6)
    panel = {(r["methods"], r["layout"], r["entries"], r["changed"]): r for r in x["cells"]}
    check(len(x["cells"]) == 12 and set(panel) == {(*m, c) for m in MENUS for c in (True, False)})
    for r in panel.values():
        verify_cell(r, n)
    tests = x["comparisons"]
    check(len(tests) == 2 and sum(t["changed"] is True for t in tests) == 1)
    check(sum(t["changed"] is False for t in tests) == 1)
    for t in tests:
        compare([panel[m, k, 20, t["changed"]] for m, k in MAIN], t, n)
    changed = next(t for t in tests if t["changed"])
    check(x["retire"] is (changed["discordant"] == 0))
    return dict(pairs=x["pairs"], histories=n, stop_variant=x["retire"],
                forward_axes=[a["axis"] for a in changed["axes"] if a["forward"]],
                cheaper_dispatches={a: [cheaper(panel[m, k, 20, True][a]) for m, k in MAIN] for a in ARMS})


if __name__ == "__main__":
    print(json.dumps(verify(json.loads(Path(__file__).with_name("aggregates.json").read_bytes()))))
