"""Recalculate public grouped results without private traces or benchmark imports."""

from itertools import product
from pathlib import Path
import json


WIDTHS, COUNTS = (40, 160, 320), (2, 8)
ARMS = ("procedure", "facts")
MARKETS = {(n, k, c) for n, k in [(0, 0), *product(WIDTHS, COUNTS)] for c in (False, True)}
METRICS = set(("direct lookup missing_first checked_standing alternative old missed_booking "
               "delivered optimal first_loss work failed_work excess remaining direct_lost lower "
               "only joint_work joint_initial joint_remaining").split())


def check(ok):
    if not ok:
        raise ValueError("Inconsistent grouped schedule counts")


def count(x):
    return type(x) is int and x >= 0


def check_arm(a, n, changed, open_job, joint):
    check(set(a) == METRICS and all(count(x) for x in a.values()))
    direct, lookup, kept = a["direct"], a["lookup"], a["checked_standing"]
    ok, alt, missing = a["delivered"], a["alternative"], a["missed_booking"]
    check(direct+lookup+a["missing_first"] == n)
    check(kept+alt+missing == lookup and a["old"] == direct+kept)
    check(a["old"]+alt == ok == joint+a["only"])
    check(a["failed_work"] == 2*missing and a["optimal"] <= ok)
    check(a["direct_lost"] <= min(direct, joint))
    check(open_job or not lookup)
    check((open_job and changed) or not a["direct_lost"])
    standing = 18 if changed else 12
    minimum = 16 if changed and open_job else standing
    check(a["work"] == minimum*ok+a["excess"])
    # Derive the first-step charge separately from any later missed booking.
    initial_count = direct if changed and open_job else lookup
    miss_loss = 2*missing if not changed else 0
    check(a["first_loss"] == 2*initial_count)
    check(a["remaining"]+a["first_loss"]-miss_loss == a["excess"])
    check(a["work"]-a["joint_work"] >= minimum*a["only"])
    check(a["work"]-a["joint_work"] <= 29*a["only"])
    check(a["joint_initial"] % 2 == 0 and 0 <= a["joint_initial"] <= 2*joint)
    check(0 <= a["first_loss"]-miss_loss-a["joint_initial"] <= 2*a["only"])
    check(0 <= a["remaining"]-a["joint_remaining"] <= 17*a["only"])
    check(a["joint_work"] == minimum*joint + a["joint_initial"] + a["joint_remaining"])
    residual = a["work"]-standing*direct-(standing+2)*kept
    if not changed or not open_job:
        check(a["optimal"] == direct)
        cheap = 0
    else:
        cheap = a["optimal"]
        check(cheap <= alt)
    # An alternative costs one of seven rates plus the lookup charge.
    possible = {16*cheap}
    fees = (17, 21, 22, 23, 25, 29) if changed else (16, 17, 21, 22, 23, 25, 29)
    for _ in range(alt-cheap):
        possible = {s+fee for s in possible for fee in fees}
    check(residual in possible)


def check_cell(row, n):
    check(set(row) == set(ARMS) | set(("width low_count changed n joint ties neither work_gap "
                                      "initial_gap remaining_gap").split()))
    check(type(row["changed"]) is bool and count(row["width"]) and count(row["low_count"]))
    check(row["n"] == n and count(row["n"]))
    both = row["joint"]
    check(all(count(row[key]) for key in ("joint", "neither", "ties")) and both <= n)
    for key in ARMS:
        check_arm(row[key], n, row["changed"], row["width"] > 0, both)
    a, b = (row[k] for k in ARMS)
    check(both+a["only"]+b["only"]+row["neither"] == n)
    check(a["lower"]+b["lower"]+row["ties"] == both)
    check(a["direct_lost"] <= b["lower"] and b["direct_lost"] <= a["lower"])
    for key in ("work", "initial", "remaining"):
        v = row[key+"_gap"]
        check((type(v) is int and v == a["joint_"+key]-b["joint_"+key]) if both else v is None)
    if both:
        check(row["work_gap"] == row["initial_gap"]+row["remaining_gap"])
        check(b["lower"]-17*a["lower"] <= row["work_gap"] <= 17*b["lower"]-a["lower"])


def check_contrast(panel, changed, axis, key, data, n):
    check(set(data) == set("fixed pooled numerator denominator positive negative tied rising".split()))

    def delta(width, count_low):
        r = panel[width, count_low, changed]
        return r["procedure"][key]-r["facts"][key]

    if axis == "width":
        table = [[delta(w, k) for w in WIDTHS] for k in COUNTS]
    elif axis == "savers":
        table = [[delta(w, k) for k in COUNTS] for w in WIDTHS]
    else:
        table = [[delta(40, 2), delta(160, 8)]]
    pooled = [sum(col) for col in zip(*table, strict=True)]
    diffs = [row[-1]-row[0] for row in table]
    check(data["fixed"] == diffs and data["pooled"] == pooled)
    check(data["numerator"] == sum(diffs) and data["denominator"] == n*len(table))
    up, level, down = (data[f] for f in ("positive", "tied", "negative"))
    check(all(count(v) for v in (up, level, down)) and up+level+down == n)
    check(up-2*len(table)*down <= sum(diffs) <= 2*len(table)*up-down)
    rising = (axis != "fixed_fraction" and min(diffs) >= 0 and sum(diffs) > 0 and up >= 2
              and sorted(pooled) == pooled and pooled[-1] > 0)
    check(data["rising"] is rising)
    return rising


def verify(data):
    check(set(data) == set("admissions pairs training estimate cells comparisons discordant_histories retire".split()))
    n = data["admissions"]
    check(count(n) and 2 <= n <= 3 and data["pairs"] == 14*n and data["estimate"] is True)
    old = data["training"]
    check(set(old) == set("practice delivered notes direct lookups".split()))
    check(all(count(x) for x in old.values()))
    check(old["practice"] == 6 and n <= old["notes"] <= 3 and n <= old["delivered"] <= 6)
    check(old["direct"] <= old["delivered"] <= old["direct"]+old["lookups"] <= 6 and old["lookups"] <= 3)
    panel = {(r["width"], r["low_count"], r["changed"]): r for r in data["cells"]}
    check(set(panel) == MARKETS and len(data["cells"]) == len(MARKETS))
    for r in panel.values():
        check_cell(r, n)
    expected = set(product((False, True), ("width", "savers", "fixed_fraction")))
    comparisons = data["comparisons"]
    check({(c["changed"], c["axis"]) for c in comparisons} == expected and len(comparisons) == 6)
    for entry in comparisons:
        check(set(entry) == set("axis changed direct lost supported".split()) and type(entry["changed"]) is bool)
        main, lost = [check_contrast(panel, entry["changed"], entry["axis"], key, entry[field], n)
                      for key, field in (("direct", "direct"), ("direct_lost", "lost"))]
        check(entry["supported"] is (entry["changed"] and main and lost))
    disc = data["discordant_histories"]
    check(count(disc) and disc <= n and data["retire"] is (disc == 0))
    upper = 0
    for w, k in product(WIDTHS, COUNTS):
        p, f = (panel[w, k, True][a] for a in ARMS)
        lower = 0
        for key in ("direct", "lookup", "missing_first"):
            lower += abs(p[key]-f[key])
            upper += min(p[key], n-f[key])
        check(lower <= 2*disc and p["direct_lost"]+f["direct_lost"] <= disc)
    check(disc <= upper)
    return dict(pairs=data["pairs"], histories=n, stop_variant=data["retire"],
                forward_axes=[c["axis"] for c in comparisons if c["supported"]])


if __name__ == "__main__":
    print(json.dumps(verify(json.loads(Path(__file__).with_name("aggregates.json").read_bytes()))))
