"""Check the grouped v52 tables using only the standard library. See the report for limits."""
from itertools import product
from pathlib import Path
import json


ARMS = ("procedure", "facts")
WIDTHS = (10, 60, 110, 160)


def require(test):
    if not test:
        raise ValueError("Inconsistent grouped observation")


def verify_group(c, n):
    closed = c["many"] is None
    require(c["widths"] == ([1] if closed else list(WIDTHS)))
    require(c["n"] == n*(2 if closed else 4))
    p, f = (c[k] for k in ARMS)
    require(c["joint"] + p["only_success"] + f["only_success"] + c["neither"] == c["n"])
    require(p["lower_price"] + f["lower_price"] + c["joint_same_fee"] == c["joint"])
    require(c["old_gap"] == p["old"]-f["old"] == c["gap_other"]+c["gap_miss"])
    require(c["gap_other"] == p["old_vs_other"]-f["old_vs_other"])
    require(c["gap_miss"] == p["old_vs_miss"]-f["old_vs_miss"])
    charge = c["joint_price_sum"]
    if c["joint"] == 0:
        require(charge is None)
    else:
        require(2*f["lower_price"]-12*p["lower_price"] <= charge <= 12*f["lower_price"]-2*p["lower_price"])
        if c["joint"] == c["n"]:
            require(charge == p["delivered_work"]-f["delivered_work"])
    for a, b in ((p, f), (f, p)):
        require(all(type(v) is int and v >= 0 for v in a.values()))
        require(a["delivered"] + a["absent"] + a["rejected"] == c["n"])
        require(a["delivered"] == c["joint"]+a["only_success"] == a["old"]+a["local_other"]+a["remote"])
        require(a["old_vs_other"] <= (b if c["changed"] else a)["lower_price"])
        require(a["old_vs_miss"] <= a["only_success"])
        require(2*a["old_vs_other"] <= a["old_vs_other_work"] <= 12*a["old_vs_other"])
        require(a["old_vs_other"] + a["old_vs_miss"] <= a["old"])
        require(12*a["rejected"] <= a["failure_work"] <= 24*a["rejected"])
        price = 24 if closed and c["changed"] else 12
        require(a["delivered_work"] == price*a["delivered"] + a["excess"] <= 24*a["delivered"])
        if closed:
            require(a["old"] == a["optimal"] == a["delivered"] and a["excess"] == 0)
        elif c["changed"]:
            require(a["optimal"] == a["remote_optimal"] <= a["remote"])
        else:
            require(a["optimal"] == a["old"] and a["remote_optimal"] == 0)


def feasible_signs(s):
    """Check compatibility of anonymous slope signs. This cannot recover history IDs."""
    n = s["n"]
    possible = tuple(product((-1, 0, 1), repeat=4))
    for rows in product(possible, repeat=n-1):
        last = tuple(a-sum(column) for a, column in zip(s["totals"], zip(*rows)))
        if max(map(abs, last)) > 1:
            continue
        effects = [sum(a*b for a,b in zip(x, (-3,-1,1,3))) for x in (*rows, last)]
        if (sum(v > 0 for v in effects) == s["positive"] and effects.count(0) == s["tied"]
                and sum(v < 0 for v in effects) == s["negative"]):
            return True
    return False


def verify(data):
    primary = data["primary"]
    n = primary["admissions"]
    require(2 <= n <= 3 and primary["pairs"] == 20*n)
    groups = {(c["changed"], c["many"]): c for c in data["groups"]}
    require(len(groups) == len(data["groups"]) == 6)
    for c in groups.values():
        verify_group(c, n)
    joint = sum(groups[True, m]["joint"] for m in (True, False))
    require(joint == primary["matched"] and primary["matched_denominator"] == 8*n)
    wide = {(c["changed"], c["many"], c["arm"]): c for c in data["wide"]}
    require(len(wide) == len(data["wide"]) == 8)
    slopes = {(c["changed"], c["many"]): c for c in data["slopes"]}
    require(len(slopes) == len(data["slopes"]) == 4)
    remote = 0
    for changed in (False, True):
        for many in (False, True):
            c = groups[changed, many]
            s = slopes[changed, many]
            require(s["n"] == n and s["denominator"] == 10*n)
            require(s["positive"]+s["tied"]+s["negative"] == n)
            require(len(s["totals"]) == 4 and all(abs(v) <= n for v in s["totals"]))
            require(sum(s["totals"]) == c["old_gap"] and feasible_signs(s))
            require(s["adjacent"] == [b-a for a, b in zip(s["totals"], s["totals"][1:])])
            require(s["numerator"] == sum(x*w for x,w in zip(s["totals"], (-3,-1,1,3))))
            for a in ARMS:
                r = wide[changed, many, a]
                require(r["n"] == 3*n and 0 <= c[a]["delivered"]-r["delivered"] <= n)
                require(r["remote"] == r["first_ten_remote"]+r["above_ten"] <= r["delivered"] <= r["n"])
                require(0 <= r["added_here"] <= r["above_ten"])
                require(0 <= r["optimal_above_ten"] <= min(r["above_ten"], r["remote_optimal"]))
                require(0 <= r["remote_optimal"] <= r["remote"] and 0 <= c[a]["remote"]-r["remote"] <= n)
                if not changed or not many:
                    require(r["optimal_above_ten"] == 0)
                if changed:
                    remote += r["remote"]
    require(primary["remote"] == remote and primary["remote_denominator"] == 12*n)
    shifts = {a: wide[True, True, a]["remote_optimal"]-wide[True, False, a]["remote_optimal"] for a in ARMS}
    require(primary["shifts"] == shifts and primary["difference"] == shifts["procedure"]-shifts["facts"])
    reached = primary["reach_by_arm"]
    for a in ARMS:
        count = sum(wide[True, m, a]["remote"] for m in (True, False))
        require(0 <= reached[a] <= min(n, count) and count <= 6*reached[a])
    require(max(0, sum(reached.values())-n) <= primary["coverage"] <= min(reached.values()))
    gate = joint >= 4*n and primary["coverage"] >= 2
    require(gate is primary["gate"])
    return dict(pairs=20*n, joint_repriced_open=joint, remote_repriced_wide=remote,
                added_repriced_wide=sum(r["above_ten"] for r in wide.values() if r["changed"]), gate=gate)


if __name__ == "__main__":
    path = Path(__file__).resolve().with_name("aggregates.json")
    print(json.dumps(verify(json.loads(path.read_bytes())), sort_keys=True))
