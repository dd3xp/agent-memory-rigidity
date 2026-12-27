"""Check grouped accounting and contrast arithmetic using only aggregates.json.

This confirms aggregate identities and bounds. It cannot authenticate responses,
reconstruct authors across cells, or verify individual exposure or arm order.
"""

from itertools import product
import json
from pathlib import Path


ARMS = ("procedure", "facts")
GRID = tuple(product((40, 320), (2, 8)))
MAIN = {("optional", n, k, True, p) for p in (1, 3) for n, k in GRID}
MAIN.update(("sale", n, k, True, 0) for n, k in GRID)
EXTRA = {("regular", n, None, True, 0) for n in (40, 320)}
EXTRA.update({("optional", 40, 2, False, 3), ("sale", 40, 2, False, 0), ("sale", 320, 8, False, 0)})
BILL = ("work", "initial", "surprise", "booking")
FIELDS = set(("direct lookup missing old returned delivered cheap opening_loss booking_loss work "
              "failed_work initial surprise booking optimal vs_lookup vs_cheaper lower only "
              "joint_work joint_initial joint_surprise joint_booking").split())


def check(ok):
    if not ok:
        raise ValueError("Inconsistent grouped tariff results")


def count(x):
    return type(x) is int and x >= 0


def arm(a, n, opened, changed, tickets, joint):
    check(set(a) == FIELDS and all(type(v) is int for v in a.values()))
    check(all(a[k] >= 0 for k in FIELDS-{"surprise", "joint_surprise"}))
    checks, direct, ok = a["lookup"], a["direct"], a["delivered"]
    check(a["optimal"] <= ok == joint + a["only"] <= n)
    check(a["missing"] <= n-ok and a["old"]+a["cheap"] <= ok)
    check(a["booking_loss"] == a["booking"])
    check(a["vs_lookup"] <= direct and a["vs_cheaper"] <= min(a["old"], joint))
    if opened == "optional":
        check(direct+checks+a["missing"] == n and a["old"] == direct+a["returned"])
        check(a["returned"] <= checks and a["failed_work"] == 2*(checks+direct-ok))
        # Expected optimum before the draw, not the hindsight optimum.
        base = (17 if tickets == 3 else 18) if changed else 12
        loss_d, loss_l = ((1, 0) if tickets == 3 else (0, 1)) if changed else (0, 2)
        check(a["opening_loss"] == direct*loss_d + checks*loss_l)
        check(a["initial"] == direct*loss_d + (ok-direct)*loss_l)
        check(a["optimal"] <= ok-(direct if loss_d else ok-direct))
        low = 16 if changed else 12
    else:
        check(direct+checks+a["returned"]+a["initial"]+a["opening_loss"] == 0)
        check(a["failed_work"] == 2*(n-ok))
        base = (16 if opened == "sale" else 20) if changed else 14
        low = base
        if changed and opened == "sale":
            check(a["optimal"] <= a["cheap"] and a["booking"] >= 4*a["old"])
        else:
            check(a["optimal"] == a["old"] and not a["cheap"] and not a["vs_cheaper"])
    if not changed:
        check(not a["cheap"])
    check(a["work"] == base*ok+a["initial"]+a["surprise"]+a["booking"])
    check(a["joint_work"] == base*joint + sum(a["joint_"+name] for name in BILL[1:]))
    for name in ("booking", "initial"):
        check(a["joint_"+name] <= a[name])
    for partial in (False, True):
        size = joint if partial else a["only"]

        def amount(key):
            return a["joint_"+key] if partial else a[key]-a["joint_"+key]

        check(low*size <= amount("work") <= 29*size)
        check(amount("initial") <= 2*size and amount("booking") <= 15*size)
        if opened != "optional" or not changed:
            check(amount("surprise") == 0)
        else:
            # A completed non-direct decision saw a minimum of 16 or 20 after the fee.
            looked = size-amount("initial") if tickets == 3 else amount("initial")
            check(0 <= looked <= size)
            shock = amount("surprise") + (1 if tickets == 3 else 3)*looked
            check(0 <= shock <= 4*looked and shock % 4 == 0)


def verify_cell(r, n):
    check(set(r) == set("start width low_count changed tickets n procedure facts joint ties neither".split())
          | {name+"_gap" for name in BILL})
    check(r["n"] == n and type(r["changed"]) is bool and count(r["tickets"]))
    p, f = (r[a] for a in ARMS)
    j = r["joint"]
    check(all(count(r[x]) for x in ("joint", "ties", "neither")))
    check(j+p["only"]+f["only"]+r["neither"] == n)
    check(p["lower"]+f["lower"]+r["ties"] == j)
    for a, b in ((p, f), (f, p)):
        arm(a, n, r["start"], r["changed"], r["tickets"], j)
        check(a["vs_cheaper"] <= b["lower"])
        check(a["vs_lookup"] <= b["lookup"])
        check(0 <= a["direct"]-a["vs_lookup"] <= b["direct"]+b["missing"])
    if r["start"] == "optional" and not p["missing"]+f["missing"]:
        check(p["vs_lookup"]-f["vs_lookup"] == p["direct"]-f["direct"])
    for name in BILL:
        expected = p["joint_"+name]-f["joint_"+name] if j else None
        check(r[name+"_gap"] == expected)
    if j:
        check(r["work_gap"] == sum(r[name+"_gap"] for name in BILL[1:]))
        check(f["lower"]-17*p["lower"] <= r["work_gap"] <= 17*f["lower"]-p["lower"])


def panels(panel, entries, n):
    check(len(entries) == 3 and {r["tickets"] for r in entries} == {0, 1, 3})
    hits = []
    for c in entries:
        check(set(c) == set("tickets n complete discordant positive tied negative paired_net recurrence axes".split()))
        t = c["tickets"]
        group = {k[1:3]: v for k, v in panel.items() if k in MAIN and k[-1] == t}
        complete = all((r[a]["missing"] == 0 if t else r[a]["delivered"] == n)
                       for r in group.values() for a in ARMS)
        check(c["complete"] is complete and c["n"] == 4*n and set(group) == set(GRID))
        main, pair = ("direct", "vs_lookup") if t else ("old", "vs_cheaper")
        changes = {name: {q: v["procedure"][name]-v["facts"][name] for q, v in group.items()}
                   for name in (main, pair)}
        up, eq, down = (c[k] for k in ("positive", "tied", "negative"))
        full = sum(changes[pair].values())
        check(full == c["paired_net"] and all(count(tick) for tick in (up, eq, down)))
        check(up+eq+down == n and up-4*down <= full <= 4*up-down)
        check(c["recurrence"] is (not t and complete and up >= 2 and full > 0))
        check(count(c["discordant"]) and c["discordant"] <= n)
        check(max(map(abs, changes[main].values())) <= c["discordant"])
        bound = sum(sum(min(r[a][main], n-r[b][main]) for a, b in (ARMS, ARMS[::-1]))
                    for r in group.values())
        check(c["discordant"] <= bound)
        check(len(c["axes"]) == 2 and {a["axis"] for a in c["axes"]} == {"width", "savers"})
        for a in c["axes"]:
            check(set(a) == {"axis", "decision", "paired", "forward"})
            for field, name in (("decision", main), ("paired", pair)):
                z = a[field]
                check(set(z) == set("numerator denominator fixed endpoints positive tied negative rising".split()))
                v0, v1, v2, v3 = [changes[name][k] for k in GRID]
                if a["axis"] == "savers":
                    v1, v2 = v2, v1
                check(z["fixed"] == [v2-v0, v3-v1] and z["endpoints"] == [v0+v1, v2+v3])
                total = v2+v3-v0-v1
                check(total == z["numerator"] and z["denominator"] == n*2)
                pos, tie, neg = (z[k] for k in ("positive", "tied", "negative"))
                check(all(count(k) for k in (pos, tie, neg)))
                check(pos+tie+neg == n and pos-4*neg <= total <= 4*pos-neg)
                check(z["rising"] is (pos >= 2 and min(z["fixed"]) >= 0 and total > 0 and v2+v3 > 0))
            check(a["forward"] is (t != 1 and complete and a["decision"]["rising"] and a["paired"]["rising"]))
            if a["forward"]:
                hits.append((t, a["axis"]))
    return hits


def volunteer(panel, branch):
    check(len(branch) == 6)
    wanted = {"lookup", "delivered", "returned", "booking_loss", "failed_work"}
    for changed, t in ((True, 1), (True, 3), (False, 3)):
        rows = [r for k, r in panel.items() if k[-2:] == (changed, t)]
        reveal = [r for r in branch if r["changed"] is changed and r["tickets"] == t]
        check(len(reveal) == 2 and {r["sale"] for r in reveal} == {True, False})
        for a in ARMS:
            for r in reveal:
                v = r[a]
                check(set(r) == set("procedure facts changed sale tickets".split()))
                check(set(v) == wanted and all(count(k) for k in v.values()))
                check(v["returned"] <= v["delivered"] <= v["lookup"])
                check(v["failed_work"] == 2*(v["lookup"]-v["delivered"]))
                if changed and r["sale"]:
                    check(v["booking_loss"] >= 4*v["returned"])
            for name in wanted:
                expect = sum(r[a][name]-(r[a]["direct"] if name == "delivered" else 0) for r in rows)
                check(expect == sum(r[a][name] for r in reveal))
            sold = next(r[a] for r in reveal if r["sale"])
            net = sum(r[a]["surprise"] for r in rows)
            checked = sum(r[a]["delivered"] for r in reveal)
            check(net == ((t*checked-4*sold["delivered"]) if changed else 0))


def verify(x):
    check(set(x) == set("admissions pairs training estimate cells comparisons retire voluntary".split()))
    n = x["admissions"]
    check(count(n) and n in (2, 3) and x["pairs"] == n*17 and x["estimate"] is True)
    old = x["training"]
    check(set(old) == set("practice delivered notes direct lookups".split()))
    check(all(count(v) for v in old.values()))
    check(old["practice"] == 6 and n <= old["notes"] <= 3 and n <= old["delivered"] <= 6)
    check(old["direct"] <= old["delivered"] <= old["direct"]+old["lookups"] <= 6 and old["lookups"] <= 3)
    panel = {tuple(r[k] for k in ("start", "width", "low_count", "changed", "tickets")): r
             for r in x["cells"]}
    check(len(x["cells"]) == 17 and set(panel) == MAIN | EXTRA)
    for r in panel.values():
        verify_cell(r, n)
    hits = panels(panel, x["comparisons"], n)
    volunteer(panel, x["voluntary"])
    check(x["retire"] is all(not v["discordant"] for v in x["comparisons"] if v["tickets"] != 1))
    return dict(pairs=x["pairs"], histories=n, stop_variant=x["retire"], forward_axes=hits)


if __name__ == "__main__":
    print(json.dumps(verify(json.loads(Path(__file__).with_name("aggregates.json").read_bytes()))))
