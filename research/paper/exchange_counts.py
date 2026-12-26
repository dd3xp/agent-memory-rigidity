"""Reconstruct the registered history exchange test from anonymous group counts only."""
from fractions import Fraction
from math import comb


ONE = ("infeasible_history", "feasible_history", "off")
MANY = ("costly_history", "cheap_history", "off")
PAIRS = (("first_vs_second", 0, 1), ("first_vs_off", 0, 2), ("second_vs_off", 1, 2))
CATEGORIES = {"persist", "stable_only", "changed_only", "neither"}


def require(value):
    if not value:
        raise ValueError("Inconsistent history exchange counts")


def nonnegative(n):
    return type(n) is int and n >= 0


def validate_cell(cell, n):
    width = cell["width"]
    single = width == 1
    roles = ONE if single else MANY
    require(cell["count"] == n and type(width) is int and type(cell["changed"]) is bool
            and set(cell["arms"]) == set(roles))
    rows = [cell["arms"][k] for k in roles]
    for r in rows:
        require(set(r) == {"submitted", "delivered", "target", "optimal", "neither", "charged", "accepted_regret"}
                and all(nonnegative(v) for v in r.values()))
        successes, hits, price = r["delivered"], r["target"], r["charged"]
        require(r["optimal"] <= successes <= r["submitted"] <= n and hits <= r["submitted"]
                and n-r["submitted"] <= r["neither"] <= n-hits)
        if single:
            require(r["optimal"] == successes == n-hits-r["neither"] and not r["accepted_regret"])
            target_charge = price
        else:
            mid = successes-hits-r["optimal"]
            require(0 <= mid <= r["neither"] and mid == r["neither"]-n+successes)
            require(width != 2 or not mid)
            require(2*mid <= r["accepted_regret"]-12*hits <= 10*mid)
            target_charge = price-r["accepted_regret"]
        rejected = r["submitted"]-successes
        require(22*successes+16*rejected <= target_charge <= (34 if single else 22)*successes+40*rejected)
    plus, minus, tie = cell["sign_counts"]
    require(all(nonnegative(v) for v in (plus, minus, tie)) and plus+minus+tie == n)
    require(plus-minus == rows[0]["target"]-rows[1]["target"] and
            plus <= min(rows[0]["target"], n-rows[1]["target"]))
    triple = cell["all_delivered"]
    together = triple["count"]
    require(nonnegative(together) and len(triple["charged"]) == 3)
    require(all(nonnegative(v) and 22*together <= v <= 34*together for v in triple["charged"]))
    if single:
        require(len(set(triple["charged"])) == 1)
    require(set(cell["comparisons"]) == {label for label, _, _ in PAIRS})
    for label, i, j in PAIRS:
        pair = cell["comparisons"][label]
        both, lost, saved, gap = (pair[k] for k in ("both", "lost", "rescued", "price_delta"))
        require(all(nonnegative(v) for v in (both, lost, saved)) and type(gap) is int)
        require(together <= both and both+lost+saved <= n and both+saved == rows[i]["delivered"]
                and both+lost == rows[j]["delivered"] and abs(gap) <= (0 if single else 12)*both)
        rest = gap-(triple["charged"][i]-triple["charged"][j])
        require(abs(rest) <= 12*(both-together))
        if not single:
            left = rows[i]["accepted_regret"]-rows[j]["accepted_regret"]-gap
            require(-12*lost <= left <= 12*saved)
    d = [r["delivered"] for r in rows]
    b01, b02, b12 = (cell["comparisons"][label]["both"] for label, _, _ in PAIRS)
    require(sum(d)-b01-b02-b12+together <= n and min(
        d[0]-b01-b02+together, d[1]-b01-b12+together, d[2]-b02-b12+together) >= 0)


def check_crossover(data, grid, n):
    require(set(data) == {"2", "3", "4"})
    for k, prices in data.items():
        require(set(prices) == {"22", "34"})
        for fee, entries in prices.items():
            require(set(entries) == {"history", "off"})
            for label, cells in entries.items():
                require(set(cells) == CATEGORIES and all(nonnegative(x) for x in cells.values())
                        and sum(cells.values()) == n)
                for changed in (False, True):
                    costly = (fee == "34") != changed
                    arm = ("costly_history" if costly else "cheap_history") if label == "history" else "off"
                    stats = grid[int(k), changed]["arms"][arm]
                    matched = cells["persist"]+cells["changed_only" if changed else "stable_only"]
                    require(matched == stats["target" if costly else "optimal"])


def combine(cells):
    roles = ONE if cells[0]["width"] == 1 else MANY
    n = sum(c["count"] for c in cells)
    arms = {a: {k: sum(c["arms"][a][k] for c in cells) for k in cells[0]["arms"][a]} for a in roles}
    pairs = {a: {k: sum(c["comparisons"][a][k] for c in cells) for k in cells[0]["comparisons"][a]}
             for a, _, _ in PAIRS}
    a, b, off = [arms[k]["target"] for k in roles]
    signs = [sum(c["sign_counts"][i] for c in cells) for i in range(3)]
    prices = [sum(c["all_delivered"]["charged"][i] for c in cells) for i in range(3)]
    return dict(scenes=n, arm_order=list(roles), arms=arms, comparisons=pairs,
                all_delivered=sum(c["all_delivered"]["count"] for c in cells),
                all_delivered_prices=prices, sign_counts=signs, net=a-b,
                first_minus_off=a-off, off_minus_second=off-b)


def reconstruct(data):
    n = data["admitted"]
    require(nonnegative(n) and n <= 6)
    if not n:
        require(data == dict(admitted=0, cells=[], crossover={}, block_summary=None))
        return dict(admitted=0, test=None)
    grid = {}
    for c in data["cells"]:
        validate_cell(c, n)
        grid[c["width"], c["changed"]] = c
    require(len(data["cells"]) == 8 and set(grid) == {(w, v) for w in range(1, 5) for v in (False, True)})
    check_crossover(data["crossover"], grid, n)
    primary = combine([c for (w, _), c in grid.items() if w > 1])
    pos, neg, _ = primary["sign_counts"]
    delta = pos-neg
    p = Fraction(min(2**(pos+neg), 2*sum(comb(pos+neg, j) for j in range(min(pos, neg)+1))),
                 2**(pos+neg))
    info = data["block_summary"]
    a, b, same = [info[k] for k in ("positive", "negative", "ties")]
    require(all(nonnegative(v) for v in (a, b, same)) and a+b+same == n and a <= pos and b <= neg
            and a-6*b <= delta <= 6*a-b)
    if n == 1:
        require(info["omit_one_range"] is None)
    else:
        lo, hi = info["omit_one_range"]
        require(type(lo) is int and type(hi) is int and delta-6 <= lo <= hi <= delta+6
                and n*lo <= (n-1)*delta <= n*hi and (lo < delta) == bool(a) and (hi > delta) == bool(b))
    return dict(admitted=n, primary=primary, test=dict(two_sided=str(p), positive=delta > 0 and p <= Fraction(1, 20)),
                single=combine([grid[1, v] for v in (False, True)]),
                stable=combine([grid[w, False] for w in (2, 3, 4)]),
                changed=combine([grid[w, True] for w in (2, 3, 4)]),
                widths={str(w): combine([grid[w, v] for v in (False, True)]) for w in (2, 3, 4)})
