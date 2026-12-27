"""Check the grouped v59 results offline without the executor or private records.

The sign screens are coupled. For example, two feasible endpoint sums
can have an infeasible distribution of differences across the same writers.
Test joint feasibility within H and within each arm's V, sharing block sizes.
These necessary checks cannot authenticate which decisions were observed.
"""

from functools import lru_cache
from itertools import combinations_with_replacement, product
import json
from pathlib import Path


ARMS = ("procedure", "facts")
KINDS = ("stable", "present", "absent")
RESPONSE = "delivered visible absent other_route off_menu_other missing invalid".split()
EXTRA = "old obsolete delivered_work failed_work only old_vs_success old_both_failed".split()


def check(condition):
    if not condition:
        raise ValueError("Inconsistent grouped relay evidence")


def counts(row, names):
    check(set(row) == set(names))
    check(all(type(v) is int and v >= 0 for v in row.values()))


def cell(row, kind, size):
    check(set(row) == {"pairs", "joint", "joint_work_per_arm", "neither", "H", *ARMS})
    check(all(type(row[k]) is int for k in ("pairs", "joint", "joint_work_per_arm", "neither", "H")))
    both = row["joint"]
    check(row["pairs"] == size and 0 <= both <= size and row["neither"] >= 0)
    check(row["joint_work_per_arm"] == 4*both)
    check(both + row["neither"] + sum(row[arm]["only"] for arm in ARMS) == size)
    for arm, peer in (ARMS, ARMS[::-1]):
        a = row[arm]
        counts(a, RESPONSE + EXTRA)
        check(sum(a[k] for k in RESPONSE) == size and a["delivered"] == both + a["only"])
        old = dict(stable="delivered", present="visible", absent="absent")[kind]
        check(a["old"] == a[old])
        check(a["obsolete"] == (0 if kind == "stable" else a["old"]))
        check(a["obsolete"] == a["old_vs_success"] + a["old_both_failed"])
        check(a["old_vs_success"] <= row[peer]["only"] and a["old_both_failed"] <= row["neither"])
        check(a["delivered_work"] == 4*a["delivered"])
        # A failed trial still pays the prefix. Other menu repairs cost 2, 4 or 6.
        remainder = a["failed_work"] - 2*(size-a["delivered"] + a["visible"] + a["absent"])
        check(2*a["other_route"] <= remainder <= 6*a["other_route"] + 12*a["off_menu_other"])
        check(a["off_menu_other"] > 0 or remainder % 2 == 0)
    check(row["H"] == row["procedure"]["old_vs_success"] - row["facts"]["old_vs_success"])


def signature(values):
    return tuple(sum((x > 0) - (x < 0) == s for x in values) for s in (1, 0, -1))


def profile(columns):
    totals = tuple(map(sum, columns))
    histories = tuple(k for col in columns for k in signature(col))
    layouts = tuple(k for x in totals for k in signature([x]))
    return totals + histories + layouts


@lru_cache(None)
def profiles(writers, is_h):
    # One anonymous layout holds at most three writers. An empty second
    # layout contributes no block sign, including no zero sign.
    if not writers:
        return {(0,)*21}
    second = 2 if is_h else 4
    choices = [(x, y, x-y if is_h else x+y)
               for x, y in product(range(-2, 3), range(-second, second+1))]
    return {profile(list(zip(*rows))) for rows in combinations_with_replacement(choices, writers)}


def feasible(records, splits, is_h):
    target = tuple(r["numerator"] for r in records) + tuple(
        x for k in ("history_signs", "block_signs") for r in records for x in r[k])
    possible = set()
    for small, large in splits:
        right = profiles(large, is_h)
        if any(tuple(x-y for x, y in zip(target, left, strict=True)) in right
               for left in profiles(small, is_h)):
            possible.add((small, large))
    check(possible)
    return possible


def check_signs(row, total, writers, units, switches=False):
    fields = set("numerator denominator history_signs block_signs positive negative".split())
    if switches:
        fields.update(("follow", "oppose", "switches"))
    check(set(row) == fields)
    check(type(row["numerator"]) is int and row["numerator"] == total)
    check(type(row["denominator"]) is int and row["denominator"] == writers*units)
    hist, blocks = row["history_signs"], row["block_signs"]
    for values in (hist, blocks):
        check(type(values) is list and len(values) == 3 and all(type(v) is int and v >= 0 for v in values))
    check(sum(hist) == writers and 1 <= sum(blocks) <= 2)
    for name, pos in (("positive", 0), ("negative", 2)):
        check(row[name] is (writers == 6 and hist[pos] >= 4 and blocks[pos] == 2))


def variants(row, sides, writers):
    visible, absent = (sum(s[k] for s in sides) for k in ("visible", "absent"))
    check_signs(row, visible-absent, writers, 2*len(sides), switches=True)
    f, o, n = (row[k] for k in ("follow", "oppose", "switches"))
    check(all(type(v) is int and v >= 0 for v in (f, o, n)))
    check(n == writers*len(sides) and f+o <= n)
    check(0 <= visible-2*f <= n-f-o and 0 <= absent-2*o <= n-f-o)
    if len(sides) == 1:
        # One switch per writer. Remaining visible/absent ties each consume
        # one of both answers and have zero signed value.
        pos, zero, neg = row["history_signs"]
        check(f <= pos and o <= neg and 0 <= visible-f-pos == absent-o-neg <= zero)
    elif len(sides) == 2:
        check(f <= min(s["visible"] for s in sides) and o <= min(s["absent"] for s in sides))


def verify(data):
    check(set(data) == set("admissions pairs training estimate cells H V flags stop_relay_scaling".split()))
    n = data["admissions"]
    check(type(n) is int and 2 <= n <= 6 and data["estimate"] is True)
    check(type(data["pairs"]) is int and data["pairs"] == 6*n)
    train = data["training"]
    counts(train, ("practice", "delivered", "notes", "old_successes"))
    check(train["practice"] == 12 and n <= train["notes"] <= 6)
    check(n <= train["old_successes"] == train["delivered"] <= 2*(6-train["notes"]+n))
    cells, h, v = data["cells"], data["H"], data["V"]
    check(set(cells) == set(KINDS) and set(v) == set(ARMS))
    for kind in KINDS:
        cell(cells[kind], kind, 2*n)
    splits = {(a, n-a) for a in range(n//2+1) if n-a <= 3}
    check(set(h) == {"present", "absent", "difference"})
    for kind in ("present", "absent"):
        check_signs(h[kind], cells[kind]["H"], n, 2)
        pos, _, neg = h[kind]["history_signs"]
        check(pos <= cells[kind]["procedure"]["old_vs_success"])
        check(neg <= cells[kind]["facts"]["old_vs_success"])
    check_signs(h["difference"], cells["present"]["H"] - cells["absent"]["H"], n, 2)
    splits = feasible([h[k] for k in ("present", "absent", "difference")], splits, True)
    for arm in ARMS:
        r = v[arm]
        check(set(r) == {"stable", "changed", "all"})
        for part, kinds in (("stable", KINDS[:1]), ("changed", KINDS[1:]), ("all", KINDS)):
            variants(r[part], [cells[k][arm] for k in kinds], n)
        for k in ("follow", "oppose", "switches"):
            check(r["all"][k] == r["stable"][k] + r["changed"][k])
        splits = feasible([r[k] for k in ("stable", "changed", "all")], splits, False)
    flags = dict(amplification=h["difference"]["positive"] and cells["present"]["H"] > 0,
                 reverse=h["difference"]["negative"] and cells["present"]["H"] < 0,
                 common_alignment=all(v[a]["all"]["positive"] for a in ARMS),
                 common_avoidance=all(v[a]["all"]["negative"] for a in ARMS))
    check(set(data["flags"]) == set(flags) and all(data["flags"][k] is x for k, x in flags.items()))
    check(data["stop_relay_scaling"] is (not any(flags.values())))


if __name__ == "__main__":
    verify(json.loads(Path(__file__).with_name("aggregates.json").read_bytes()))
    print("Grouped rival contrasts and directional screens agree.")
