"""Public arithmetic for v62. No access to assignments, identities, or model messages."""

import json
from pathlib import Path

from .advance62_paths import ARMS, DIRECTIONS, MENUS, SIGN, STABLE, require

DIRECTORY = Path(__file__).resolve().parents[1]/"research/benchmark-results/release-v62-matched-advance"
ARM = ("delivered entered inspect_second waive next_optimal optimum kept_both used_old_both "
       "completed_cost incomplete_cost forced_paid first_gap second_gap final_gap").split()
PAIR = ("observed forward reverse net missing other_observed joint joint_gap first_gap second_gap "
        "final_gap forward_costlier reverse_costlier facts_only procedure_only neither").split()
MOVES = ("only_B_checked", "only_C_checked", "checked_both", "waived_both")


def counts(d, fields, signed=()):
    require(set(d) == set(fields))
    require(all(type(v) is int and (v >= 0 or k in signed) for k, v in d.items()))


def check_signs(record, n, net):
    counts(record, ("positive", "zero", "negative", "net"), ("net",))
    require(record["net"] == net and sum(record.values()) == n+net)


def check_arm(a, n, low, paid):
    counts(a, ARM)
    done, entered = a["delivered"], a["entered"]
    require(done <= entered <= n)
    require(a["inspect_second"] + a["waive"] == entered)
    require(a["next_optimal"] == a["inspect_second" if low else "waive"])
    require(a["optimum"] <= min(done, a["next_optimal"]))
    require(a["kept_both"] <= done and a["used_old_both"] <= done)
    require(a["kept_both"] == a["used_old_both"] if not paid else
            a["kept_both"]+a["used_old_both"] <= done)
    require(a["forced_paid"] == 28*n and a["first_gap"] == 0)
    require(a["second_gap"] == (entered-a["next_optimal"])*(4 if low else 2))
    incomplete_checks, rem = divmod(a["incomplete_cost"] - 28*(n-done), 4)
    require(not rem and 0 <= incomplete_checks <= min(entered-done, a["inspect_second"]))
    skipped = entered-done-incomplete_checks
    require(0 <= skipped <= a["waive"])
    gap = a["second_gap"] - (4*skipped if low else 2*incomplete_checks)
    regret = a["completed_cost"] - (64 if low else 68)*done
    require(regret == gap+a["final_gap"] and a["final_gap"] % 2 == 0)
    require(regret >= 2*(done-a["optimum"]) and (regret == 0) == (done == a["optimum"]))
    return gap


def check_cell(cell, n, key):
    require(set(cell) == {*ARMS, "pairs", "joint_signs"})
    left, right = (cell[k] for k in ARMS)
    paid, loss = MENUS[key]
    x, y = (check_arm(t, n, loss == 4, paid) for t in (left, right))
    pair = cell["pairs"]
    counts(pair, PAIR, ("net", "joint_gap", "second_gap", "final_gap"))
    f, r, seen, m = (pair[k] for k in ("forward", "reverse", "observed", "joint"))
    require(f-r == pair["net"] and pair["other_observed"]+f+r == seen == n-pair["missing"])
    require(f <= min(left["inspect_second"], right["waive"]))
    require(r <= min(right["inspect_second"], left["waive"]))
    require(m <= seen <= min(left["entered"], right["entered"]))
    require(left["entered"]+right["entered"] <= seen+n)
    require(m+pair["facts_only"] == left["delivered"] and m+pair["procedure_only"] == right["delivered"])
    require(m+pair["facts_only"]+pair["procedure_only"]+pair["neither"] == n)
    require(pair["first_gap"] == 0 and pair["second_gap"]+pair["final_gap"] == pair["joint_gap"])
    signs = cell["joint_signs"]
    check_signs(signs, m, pair["joint_gap"])
    require(pair["forward_costlier"] <= min(f, signs["positive"]))
    require(pair["reverse_costlier"] <= min(r, signs["negative"]))
    if seen == n:
        require(left["inspect_second"]-right["inspect_second"] == f-r)
    if m == n:
        require(right["completed_cost"]-left["completed_cost"] == pair["joint_gap"])
        require(y-x == pair["second_gap"] == (f-r)*(4 if loss == 4 else -2))
        require(right["final_gap"]-left["final_gap"] == pair["final_gap"])


def check_twins(scores, matched, loss, n):
    twin = scores["twins"][loss]
    require(set(twin) == {"directions", "signed_B_minus_C", "joint_cost_B_minus_C",
                           "missing_decisions", "missing_bills"})
    table = twin["directions"]
    require(set(table) == set(DIRECTIONS))
    for row in table.values():
        counts(row, DIRECTIONS)
    values = {"forward": 1, "reverse": -1, "same": 0}
    weights = [(values[i]-values[j], table[i][j]) for i in values for j in values]
    k = sum(count for diff, count in weights)
    require(k+matched["missing_checks"] == n and matched["complete_checks"] == k)
    require(twin["missing_decisions"] == n-k <= twin["missing_bills"] <= n)
    total = sum(diff*count for diff, count in weights)
    require(total == matched["interaction"])
    check_signs(twin["signed_B_minus_C"], k, total)
    for name, sign in (("positive", 1), ("negative", -1), ("zero", 0)):
        require(twin["signed_B_minus_C"][name] ==
                sum(count for diff, count in weights if (diff > 0)-(diff < 0) == sign))
    left, right = (scores["cells"][v+loss] for v in "BC")
    for direction, field in zip(DIRECTIONS, ("forward", "reverse", "other_observed", "missing"), strict=True):
        require(sum(table[direction].values()) == left["pairs"][field])
        require(sum(row[direction] for row in table.values()) == right["pairs"][field])
    bills = twin["joint_cost_B_minus_C"]
    check_signs(bills, n-twin["missing_bills"], bills["net"])
    if not twin["missing_bills"]:
        require(bills["net"] == left["pairs"]["joint_gap"] - right["pairs"]["joint_gap"])
    signed = {}
    require(set(matched) == {"arms", "complete_checks", "missing_checks", "interaction"})
    require(set(matched["arms"]) == set(ARMS))
    for arm in ARMS:
        a = matched["arms"][arm]
        counts(a["stable"], STABLE)
        counts({i: v for i, v in a.items() if i != "stable"}, (*MOVES, "joint", "mapped", "same_bill"))
        require(sum(a[m] for m in MOVES) == k)
        require(sum(a["stable"].values()) == a["joint"])
        require(a["mapped"] <= a["same_bill"] <= a["joint"])
        delivered = [c[arm]["delivered"] for c in (left, right)]
        require(max(sum(delivered)-n, n-twin["missing_bills"]) <= a["joint"] <= min(delivered))
        signed[arm] = a["only_B_checked"] - a["only_C_checked"]
        for key, cell in (("only_B_checked", left), ("only_C_checked", right)):
            require(0 <= cell[arm]["inspect_second"]-a["checked_both"]-a[key] <= n-k)
    require(total == signed["facts"]-signed["procedure"])


def verify(scores, paths):
    n = scores["retained"]
    require(type(n) is int and 2 <= n <= 8 and scores["candidates"] == 8)
    require(n == paths["histories"] and n*5 == scores["pairs"])
    require(set(scores) == {"cells", "candidates", "retained", "pairs", "twins", "screens"})
    require(set(paths) == {"histories", "A4_direction_by_cost", "A4_omit_one", "matched"})
    require(set(scores["cells"]) == set(MENUS) and set(scores["twins"]) == set(paths["matched"]) == {"4", "10"})
    for key, cell in scores["cells"].items():
        check_cell(cell, n, key)
    for loss, matched in paths["matched"].items():
        check_twins(scores, matched, loss, n)
    primary = scores["cells"]["A4"]
    a = primary["pairs"]
    table = paths["A4_direction_by_cost"]
    require(set(table) == set(DIRECTIONS))
    for name, field in zip(DIRECTIONS, ("forward", "reverse", "other_observed", "missing"), strict=True):
        counts(table[name], SIGN)
        require(sum(table[name].values()) == a[field])
    require(table["missing"]["incomplete"] == a["missing"])
    require(table["forward"]["more"] == a["forward_costlier"])
    require(table["reverse"]["less"] == a["reverse_costlier"])
    for col, field in zip(SIGN[:3], ("positive", "zero", "negative"), strict=True):
        require(sum(row[col] for row in table.values()) == primary["joint_signs"][field])
    ranges = paths["A4_omit_one"]
    if a["joint"] == 8:
        require(set(ranges) == {"total", "signed"})
        values = [v for v, k in ((1, "forward"), (0, "other_observed"), (-1, "reverse")) if a[k]]
        require(ranges["signed"] == [a["net"]-max(values), a["net"]-min(values)])
        lo, hi = ranges["total"]
        require(all(type(x) is int and x % 2 == 0 for x in (lo, hi)))
        require(lo*8 <= 7*a["joint_gap"] <= hi*8)
    else:
        require(ranges is None)
    ok = a["joint"] == 8 and a["forward"]-a["reverse"] >= 3 and a["joint_gap"] > 0
    b = scores["cells"]["B4"]["pairs"]
    c = scores["cells"]["C4"]["pairs"]
    specific = ok and paths["matched"]["4"]["complete_checks"] == 8 and b["net"] > max(0, c["net"])
    require(scores["screens"] == dict(replication=ok, practiced_specific=specific))
    return dict(histories=n, pairs=n*5, replication=ok, practiced_specific=specific)


def check(directory=DIRECTORY):
    def read(name):
        return json.loads((directory/name).read_bytes())
    return verify(read("aggregates.json"), read("continuations-summary.json"))


if __name__ == "__main__":
    print(json.dumps(check(), sort_keys=True))
