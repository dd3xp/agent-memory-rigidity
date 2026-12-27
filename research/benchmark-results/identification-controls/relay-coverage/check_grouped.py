"""Check released arithmetic and the graph-only example without access to any responses."""

from collections import Counter
from fractions import Fraction
import json
from math import comb, isfinite
from pathlib import Path
import runpy


HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1]/"release-v59-relay-rival"
NAMES = ("filler", "visible", "hidden")
TOL = 0.00003
POOLS = {"2": (7, 6), "4": (21, 20), "6": (24, 19)}


def check(ok):
    if not ok:
        raise ValueError("Inconsistent anonymous totals")


def count(x):
    return type(x) is int and x >= 0


def close(a, b):
    return abs(a-b) <= TOL


def numbers(d, names):
    check(set(d) == set(names))
    check(all(type(x) in (float, int) and isfinite(x) and x >= 0 for x in d.values()))


def bounded(redraw, eligible):
    check(eligible*19/24 - TOL <= redraw <= eligible*20/21 + TOL)


def decomposition(n, actual, expected, fixed, hit):
    check(count(hit) and count(fixed) and 0 <= hit <= fixed <= n)
    # Invariant cells include invariant misses.
    upper = n - (fixed-hit)
    check(hit <= actual <= upper and hit-TOL <= expected <= upper+TOL)


def group_values(rec):
    check(set(rec) == {"actual", "matched"} and len(rec["matched"]) == 3)
    a = rec["actual"]
    numbers(a, ("n", "success", "missing", "invalid", "wrong", "eligible", "redraw", *NAMES))
    check(all(count(x) for k, x in a.items() if k != "redraw"))
    n = a["wrong"]
    check(n + a["invalid"] + a["missing"] + a["success"] == a["n"])
    check(a["filler"] <= a["eligible"] <= n-a["hidden"]-a["visible"])
    bounded(a["redraw"], a["eligible"])
    keys = ["eligible_reference", "both_redrawn", "singleton"]
    for name in NAMES:
        keys.extend([name, "fixed_"+name, "forced_hit_"+name])
    prev = Counter()
    for row in rec["matched"]:
        numbers(row, keys)
        check(count(row["singleton"]) and prev["singleton"] <= row["singleton"] <= n)
        check(row["filler"] <= row["eligible_reference"] + TOL)
        check(row["eligible_reference"] + row["visible"] + row["hidden"] <= n + TOL)
        bounded(row["both_redrawn"], row["eligible_reference"])
        for k in NAMES:
            hit, fixed = "forced_hit_"+k, "fixed_"+k
            decomposition(n, a[k], row[k], row[fixed], row[hit])
            check(row[fixed] >= row["singleton"] and row[hit] >= prev[hit])
            check(row[fixed]-row[hit] >= prev[fixed]-prev[hit])
        prev = row
    return [a] + rec["matched"]


def redraw_values(d, a):
    check(set(d) == {"distinct_per_draw", "eligible_by_size", "distinct_rows", "nonempty_pools",
                     "mean", "fraction_covering_all"})
    check(set(d["distinct_per_draw"]) == set(d["eligible_by_size"]) == set(POOLS))
    mean, chance = Fraction(), Fraction(1)
    distinct = used = occurrences = 0
    for key, (n, m) in POOLS.items():
        counts = d["distinct_per_draw"][key]
        total = d["eligible_by_size"][key]
        check(len(counts) == 6 and counts == sorted(counts) and count(total))
        check(all(count(x) and x <= m for x in counts) and sum(counts) <= total)
        check(bool(total) == bool(sum(counts)))
        occurrences += total
        mean += total * Fraction(m, n)
        for size in counts:
            used += int(size > 0)
            distinct += size
            # Condition on the required rows, choose the rest freely.
            chance *= Fraction(comb(n-size, m-size), comb(n, m))
    check(occurrences == a["eligible"] == a["filler"])
    check(count(d["distinct_rows"]) and count(d["nonempty_pools"]))
    check(distinct == d["distinct_rows"] and used == d["nonempty_pools"])
    check(d["mean"] == str(mean) and close(a["redraw"], float(mean)))
    check(d["fraction_covering_all"] == str(chance))


def orbit_values(o, a):
    check(set(o) == {"state", "state_and_practice"})
    prev = Counter()
    labels = ("eligible", *NAMES)
    for mode in ("state", "state_and_practice"):
        row = o[mode]
        keys = ["n", "singleton"]
        for k in labels:
            keys.extend([k, "forced_hit_"+k, "forced_miss_"+k])
        numbers(row, keys)
        check(count(row["n"]) and row["n"] == a["wrong"])
        check(count(row["singleton"]) and prev["singleton"] <= row["singleton"] <= row["n"])
        check(row["filler"] <= row["eligible"] + TOL)
        check(row["eligible"]+row["visible"]+row["hidden"] <= row["n"] + TOL)
        for k in labels:
            h, m = "forced_hit_"+k, "forced_miss_"+k
            check(row[h] >= prev[h] and row[m] >= prev[m] and row[h]+row[m] >= row["singleton"])
            decomposition(row["n"], a[k], row[k], row[h]+row[m], row[h])
        prev = row


def verify(out, sym, original, plan):
    check(set(out) == {"groups", "redraw"})
    groups = out["groups"]
    levels = {"changed": ["present", "absent"], "stable": ["stable"]}
    arms = ("facts", "procedure")
    check(set(groups) == {"all"} | {l+"_"+a for a in arms for l in levels})
    rows = {k: group_values(v) for k, v in groups.items()}
    a = groups["all"]["actual"]
    check(a["n"] == 72)
    for phase, cells in levels.items():
        for arm in arms:
            r = rows[phase+"_"+arm][0]
            check(r["n"] == sum(original["cells"][c]["pairs"] for c in cells))
            for col, src in (("filler", "other_route"), ("visible", "visible"), ("hidden", "absent"),
                             ("success", "delivered"), ("missing", "missing"), ("invalid", "invalid")):
                check(r[col] == sum(original["cells"][c][arm][src] for c in cells))
    for i, overall in enumerate(rows["all"]):
        for key, value in overall.items():
            check(close(value, sum(r[i][key] for k, r in rows.items() if k != "all")))
    redraw_values(out["redraw"], a)
    check(set(sym) == {"observed_conditioning", "synthetic"})
    orbit_values(sym["observed_conditioning"], a)
    demo = runpy.run_path(str(HERE/"state_symmetry.py"))["demonstration"]
    check(sym["synthetic"] == demo(plan))


def load(path):
    return json.loads(path.read_bytes())


if __name__ == "__main__":
    verify(load(HERE/"grouped.json"), load(HERE/"symmetry.json"),
           load(BASE/"aggregates.json"), load(BASE/"plan.json"))
    print("OK: published totals, conditioning bounds, draw arithmetic and synthetic policies")
