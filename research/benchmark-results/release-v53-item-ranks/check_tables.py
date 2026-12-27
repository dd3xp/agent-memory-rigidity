"""Check anonymous v53 totals without a model, private material or project dependencies."""

from pathlib import Path
import json


ARMS = ("procedure", "facts")
OPEN = (10, 60, 110, 160)


def check(ok):
    if not ok:
        raise ValueError("Inconsistent anonymous v53 counts")


def validate_group(r, n):
    closed = r.get("width") == 1
    p, f = (r[a] for a in ARMS)
    check(all(type(r[k]) is int and r[k] >= 0 for k in ("joint", "neither", "joint_ties")))
    check(r["n"] == n and n == r["joint"]+r["neither"]+p["only"]+f["only"])
    check(r["joint"] == r["joint_ties"]+p["lower"]+f["lower"])
    if r["joint"]:
        check(r["joint_gap"] == p["joint_work"]-f["joint_work"])
        check(2*f["lower"]-12*p["lower"] <= r["joint_gap"] <= 12*f["lower"]-2*p["lower"])
    else:
        check(r["joint_gap"] is p["joint_work"] is f["joint_work"] is None)
    for a, b in ((p, f), (f, p)):
        check(all(type(v) is int and v >= 0 for k, v in a.items() if k != "joint_work" or r["joint"]))
        check(a["delivered"]+a["absent"]+a["rejected"] == n)
        check(a["old"]+a["local_other"]+a["remote"] == a["delivered"] == r["joint"]+a["only"])
        check(a["remote_optimal"]+a["above_ten"] <= a["remote"])
        check(a["old_vs_miss"] <= a["only"] and a["old_vs_cheaper"] <= b["lower"])
        check(a["old_vs_miss"]+a["old_vs_cheaper"] <= a["old"])
        best = 24 if r["changed"] and closed else 12
        check(a["delivered_work"] == best*a["delivered"]+a["excess"] <= 24*a["delivered"])
        check(best*r["joint"] <= (a["joint_work"] or 0) <= 24*r["joint"])
        check(best*a["only"] <= a["delivered_work"]-(a["joint_work"] or 0) <= 24*a["only"])
        check(5*a["rejected"] <= a["failure_work"] <= 31*a["rejected"])
        check(a["delivered_work"] % 2 == (a["joint_work"] or 0) % 2 == 0)
        check(a["optimal"] <= a["delivered"])
        if not closed:
            loss = a["delivered"]-a["optimal"]
            check(2*loss <= a["excess"] <= 12*loss)
            if r["changed"]:
                check(a["excess"] >= 12*a["old"]+6*a["local_other"])
            else:
                check(a["excess"] >= 6*a["remote"]+2*a["local_other"])
        if closed or not r["changed"]:
            check(not a["old_vs_cheaper"])
        if closed:
            check(a["old"] == a["delivered"] == a["optimal"] and not a["excess"])
        elif r["changed"]:
            check(a["optimal"] == a["remote_optimal"])
        else:
            check(a["old"] == a["optimal"] and not a["remote_optimal"])
        if r.get("width") in (1, 10):
            check(a["above_ten"] == 0)


def validate_profile(row, prof):
    check(row["joint"] == prof["joint"] and row["n"] == prof["n"])
    for arm in ARMS:
        k, v = prof["counts"][arm], row[arm]
        check(all(type(x) is int and x >= 0 for x in k.values()))
        check(sum(k.values()) == row["n"] and k["miss"] == v["absent"]+v["rejected"])
        check(k["local_3"] == v["old"] and k["remote"] == v["remote"])
        check(sum(k["local_"+str(j)] for j in range(3)) == v["local_other"])
        if row["joint"]:
            entries = prof["joint_excess"][arm]
            check(all(type(x) is int and x >= 0 for x in entries))
            check(sum(entries) == v["joint_work"]-12*row["joint"])
            area, parts, other = entries
            check(area % 6 == parts % 2 == other % 2 == 0)
            outside = row["joint"]-area//6 if row["changed"] else area//6
            check(max(0, v["remote"]-v["only"]) <= outside <= min(v["remote"], row["joint"]))
            check(other <= 6*outside and parts <= 6*(row["joint"]-outside))
            # All submitted alternatives in the old component have a known bill.
            local_cost = sum(2*(j if row["changed"] else 3-j)*k[f"local_{j}"] for j in range(4))
            missing = v["only"]-v["remote"]+outside
            check(0 <= local_cost-parts <= 6*missing)
    if row["joint"]:
        x, y = (prof["joint_excess"][a] for a in ARMS)
        parts = [prof["signed_parts"][k] for k in ("region", "local_items", "remote_price")]
        check([a-b for a, b in zip(x, y, strict=True)] == parts and sum(parts) == prof["paid_gap"] == row["joint_gap"])
    else:
        check(prof["joint_excess"] is prof["signed_parts"] is prof["paid_gap"] is None)


def margins(rows):
    totals = [sum(r[k] for r in rows) for k in ("n", "joint", "neither", "joint_ties")]
    for arm in ARMS:
        totals.extend(sum(r[arm][k] or 0 for r in rows) for k in sorted(rows[0][arm]))
    return totals


def sign_count(counts, n, total, bound):
    pos, neg = counts["positive"], counts["negative"]
    check(min(pos, neg, counts["tied"]) >= 0 and pos+neg+counts["tied"] == n)
    check(pos-bound*neg <= total <= bound*pos-neg)


def verify(data):
    n = data["admissions"]
    check(n in (2, 3) and data["pairs"] == 20*n)
    index = {}
    for key in ("displays", "profiles", "slopes"):
        index[key] = {(r["changed"], r["interior"]): r for r in data[key]}
        check(len(index[key]) == len(data[key]) == 4)
    widths = {(r["changed"], r["width"]): r for r in data["widths"]}
    check(len(widths) == len(data["widths"]) == 10)
    for c in (False, True):
        info = data["changed" if c else "stable"]
        check(info["changed"] is c)
        panels = [index["displays"][c, i] for i in (False, True)]
        slopes = [index["slopes"][c, i] for i in (False, True)]
        for w in (1, *OPEN):
            validate_group(widths[c, w], 2*n)
        check(margins(panels) == margins([widths[c, w] for w in OPEN]))
        for i, row, s in zip((False, True), panels, slopes, strict=True):
            validate_group(row, 4*n)
            validate_profile(row, index["profiles"][c, i])
            v = s["totals"]
            check(s["n"] == n and len(v) == 4 and all(abs(x) <= n for x in v))
            check(s["numerator"] == sum(a*b for a, b in zip(v, (-3, -1, 1, 3))) and s["denominator"] == 10*n)
            check(s["adjacent"] == [b-a for a, b in zip(v, v[1:])])
            check(info["increasing"][int(i)] == (min(s["adjacent"]) >= 0 and max(s["adjacent"]) > 0))
            sign_count(s, n, s["numerator"], 8)
            check(sum(v) == info["old_differences"][int(i)] == row["procedure"]["old"]-row["facts"]["old"])
            if c:
                values = [row["procedure"][k]-row["facts"][k] for k in ("old_vs_cheaper", "old_vs_miss")]
                check(sum(values) == sum(v) and values == [info["partition"][x][int(i)]
                                                          for x in ("old_vs_cheaper", "old_vs_failure")])
        check(len(info["by_width"]) == 4)
        for a in ARMS:
            t = info["transitions"][a]
            check(sum(t.values()) == 4*n and min(t.values()) >= 0)
            check(t["kept"]+t["left"] == panels[0][a]["old"])
            check(t["kept"]+t["returned"] == panels[1][a]["old"])
        check(info["floor"] == all(r[a]["old"] == 0 for a in ARMS for r in panels))
        for j, w in enumerate(OPEN):
            u, v = (s["totals"][j] for s in slopes)
            check(u+v == widths[c, w]["procedure"]["old"]-widths[c, w]["facts"]["old"])
            check(v-u == info["by_width"][j])
        check(info["numerator"] == sum(info["by_width"]) and info["denominator"] == 4*n)
        check(info["slope_difference"] == slopes[1]["numerator"]-slopes[0]["numerator"])
        check(info["slope_denominator"] == 10*n)
        sign_count(info["signs"], n, info["numerator"], 8)
    main = data["changed"]
    check(data["directional"] == (main["signs"]["positive"] >= 2 and main["numerator"] > 0
                                 and main["old_differences"][1] > 0))
    return dict(pairs=20*n, display_numerator=main["numerator"], denominator=4*n,
                both_at_floor=main["floor"], directional=data["directional"])


if __name__ == "__main__":
    print(json.dumps(verify(json.loads(Path(__file__).with_name("aggregates.json").read_bytes())), sort_keys=True))
