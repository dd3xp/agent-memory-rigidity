"""Reconcile grouped v54 counts without loading a model, decisions or private records."""

import json
from pathlib import Path


ARMS = ("procedure", "facts")
WIDTHS = (1, 10, 60, 110, 160)
PARTS = ("old_vs_cheaper", "old_vs_dearer", "old_vs_failure")
METRICS = ("old", "component", *PARTS)
SCALES = ("flat", "split", "split_minus_flat")


def require(ok):
    if not ok:
        raise ValueError("Inconsistent v54 margins")


def check_cell(r, n):
    w, changed, split = r["width"], r["changed"], r["split"]
    require(type(changed) is type(split) is bool and w in WIDTHS and r["n"] == n)
    p, f = (r[a] for a in ARMS)
    require(all(type(r[k]) is int and r[k] >= 0 for k in ("joint", "joint_ties", "neither")))
    require(r["joint"]+p["only"]+f["only"]+r["neither"] == n)
    require(r["joint"] == p["lower"]+f["lower"]+r["joint_ties"])
    if r["joint"]:
        require(r["paid_gap"] == p["joint_work"]-f["joint_work"])
    else:
        require(r["paid_gap"] is None and p["joint_work"] == f["joint_work"] == 0)
    best = (14 if w > 1 else 18) if changed else 12
    old = 18 if changed else 12
    for a, b in ((p, f), (f, p)):
        require(all(type(x) is int and x >= 0 for x in a.values()))
        require(a["rejected"]+a["absent"]+a["delivered"] == n)
        require(a["delivered"] == r["joint"]+a["only"] == a["component"]+a["remote"])
        require(a["component"] == a["old"]+a["local_other"])
        require(a["optimal"] == (a["remote_optimal"] if best < old else a["old"]))
        require(a["remote_optimal"] == (a["optimal"] if best < old else 0))
        require(a["above_ten"]+a["remote_optimal"] <= a["remote"])
        require(a["delivered_work"] == best*a["delivered"]+a["excess"])
        require(best*r["joint"] <= a["joint_work"] <= 22*r["joint"])
        require(best*a["only"] <= a["delivered_work"]-a["joint_work"] <= 22*a["only"])
        minimum_rejected = 13 if changed else 12
        require(minimum_rejected*a["rejected"] <= a["failure_work"] <= 26*a["rejected"])
        if w <= 10:
            require(a["above_ten"] == 0)
        if w == 1:
            require(a["old"] == a["delivered"] and a["excess"] == 0)
        if not changed or w == 1:
            require(a["old_vs_cheaper"] == 0)
        if changed and not split:
            require(a["old_vs_cheaper"] <= b["optimal"])
        require(a["old_vs_cheaper"] <= b["lower"] and a["old_vs_dearer"] <= a["lower"])
        require(a["old_vs_failure"] <= a["only"])
        common = a["old"]-sum(a[k] for k in PARTS)
        require(0 <= common == b["old"]-sum(b[k] for k in PARTS) <= r["joint_ties"])
    require(sum(a[k] for a in (p, f) for k in PARTS)+common <= n)


def check_trend(t, a, n):
    d = [b-x for x, b in zip(a, a[1:])]
    require(t["n"] == n and t["totals"] == a and t["adjacent"] == d)
    require(t["relative_to_ten"] == [x-a[0] for x in a])
    # A weighting of the three adjacent changes, computed independently of the executor.
    require(t["numerator"] == 3*d[0]+4*d[1]+3*d[2] and t["denominator"] == 10*n)
    require(all(type(t[k]) is int and t[k] >= 0 for k in ("positive", "tied", "negative")))
    require(t["positive"]+t["tied"]+t["negative"] == n)
    require(t["positive"]-16*t["negative"] <= t["numerator"] <= 16*t["positive"]-t["negative"])


def check_bills(row, cells, n):
    ws, c = row["widths"], row["changed"]
    count = n*len(ws)
    require(count == row["opportunities"])
    sub = [[cells[w, c, s] for w in ws] for s in (False, True)]
    four = row["complete"]
    require(isinstance(four, int) and 0 <= four <= count)
    def both(k, key, count_both):
        sets = [[r[k][key] if k else r[key] for r in side] for side in sub]
        require(sum(max(0, a+b-n) for a, b in zip(*sets)) <= count_both <= sum(map(min, *sets)))
    both(None, "joint", four)
    for a in ARMS:
        m = row["arms"][a]
        both(a, "delivered", m["both_delivered"])
        require(0 <= m["exact_same"] <= m["both_delivered"] and four <= m["both_delivered"])
        require(0 <= m["selected_discounted"] <= sum(r[a]["above_ten"] for r in sub[1]))
    matrix, parts = row["price_gaps"], row["decomposition"]
    if not four:
        require(matrix is None and parts is None)
        return
    (aa, ab), (ba, bb) = matrix
    for side, diag in zip(sub, (aa, bb)):
        require(abs(diag-sum(r["paid_gap"] or 0 for r in side)) <= 10*(sum(r["joint"] for r in side)-four))
    for side, delta in zip(sub, (ab-aa, bb-ba)):
        require(delta % 3 == 0 and abs(delta) <= 3*sum(r[a]["above_ten"] for r in side for a in ARMS))
    require(parts["net"] == bb-aa)
    require(parts["twice_repricing"] == (ab-aa)+(bb-ba))
    require(parts["twice_selection"] == (ba-aa)+(bb-ab))
    require(parts["twice_selection"]+parts["twice_repricing"] == 2*parts["net"])


def check(data):
    n = data["admissions"]
    require(n in (2, 3) and data["pairs"] == n*20 and data["estimate"] is True)
    require(len(data["cells"]) == 20 and len(data["open_totals"]) == 4 and len(data["trends"]) == 10)
    cells = {(r["width"], r["changed"], r["split"]): r for r in data["cells"]}
    totals = {(r["changed"], r["split"]): r for r in data["open_totals"]}
    trends = {(r["changed"], r["metric"]): r for r in data["trends"]}
    discordances = []
    for c in (False, True):
        for s in (False, True):
            for w in WIDTHS:
                r = cells[w, c, s]
                check_cell(r, n)
                if c and w > 1:
                    discordances.append(sum(r[a][k] for a in ARMS for k in PARTS))
            sub = [cells[w, c, s] for w in WIDTHS[1:]]
            roll = totals[c, s]
            for a in ARMS:
                require(roll[a] == {k: sum(x[a][k] for x in sub) for k in sub[0][a]})
            for k in ("joint", "joint_ties", "neither", "n"):
                require(roll[k] == sum(x[k] for x in sub))
            require(roll["paid_gap"] == (sum(x["paid_gap"] or 0 for x in sub) if roll["joint"] else None))
        for k in METRICS:
            rows = [[cells[w, c, s]["procedure"][k]-cells[w, c, s]["facts"][k]
                     for w in WIDTHS[1:]] for s in (False, True)]
            rows.append([b-a for a, b in zip(*rows)])
            for label, vector in zip(SCALES, rows, strict=True):
                check_trend(trends[c, k][label], vector, n)
    require(max(discordances) <= data["discordant_histories"] <= min(sum(discordances), n))
    require(data["stop_same_endpoint"] == (data["discordant_histories"] < 2))
    main = trends[True, "old"]["flat"]
    rising = sorted(main["totals"]) == main["totals"] and main["totals"][-1] > main["totals"][0]
    require(data["directional"] == (rising and main["positive"] >= 2 and main["numerator"] > 0
                                     and main["totals"][-1] > 0))
    require(len(data["billing"]) == 4 and {(x["changed"], tuple(x["widths"])) for x in data["billing"]}
            == {(c, w) for c in (True, False) for w in (WIDTHS[1:2], WIDTHS[2:])})
    for bill in data["billing"]:
        check_bills(bill, cells, n)
    return dict(pairs=data["pairs"], arms=2, directional=data["directional"],
                slope_numerator=main["numerator"], denominator=main["denominator"],
                interpretation="Grouped arithmetic only. History identities and raw responses remain private.")


if __name__ == "__main__":
    print(json.dumps(check(json.loads(Path(__file__).with_name("aggregates.json").read_bytes()))))
