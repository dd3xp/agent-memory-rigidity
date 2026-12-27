"""Paired synthetic search on the signed v57 plan, varying practice exposure only."""

from collections import Counter
from fractions import Fraction as F
from hashlib import sha256
from itertools import combinations, product
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
PLAN = HERE.parents[1] / "release-v57-relay-methods" / "plan.json"
DIGEST = "837eb91f90ba6a08e07d28137bc3680026f6876ffd721dd1e0e3b2b2547e0740"
GRID = tuple(product((8, 16), (3, 5)))
CONDITIONS = ("original", "swapped", "balanced")


def need(job, move):
    return frozenset(job["initial"]) ^ frozenset(move) ^ frozenset(job["target"])


def outcome(job, move):
    """Execute both edges. A bill is counted only after an exact delivery."""
    fix = need(job, move)
    final = set(job["initial"]) ^ set(move) ^ fix
    assert final == set(job["target"])
    return 2 + len(fix)


def practice_variants(g, menus):
    previous = g["practice"][1]
    old, prior = g["old"], previous["routes"]
    assert prior == menus[8, 3, False]["routes"]
    first = g["practice"][0]
    assert set(first["routes"].values()) == {old}
    assert need(first, old) == need(previous, old)

    def medium(menu):
        return {m for m in menu.values() if len(need(previous, m)) == 4}

    low = medium(prior)
    extra = medium(menus[8, 5, False]["routes"])-low
    assert len(low) == len(extra) == 2
    for n, k in GRID:
        assert medium(menus[n, k, False]["routes"]) == (low if k == 3 else low | extra)
    used = set().union(*(set(r["routes"].values()) for r in menus.values()))
    changed = menus[8, 3, True]

    def fresh(size, count):
        moves = ("".join(t) for t in combinations("ABCDEFGHIJKL", 6))
        pool = [m for m in moves if m not in used and len(set(m) ^ set(old)) == 6
                and len(need(previous, m)) == len(need(changed, m)) == size]
        assert len(pool) >= count
        return pool[:count]

    far = sorted({m for m in prior.values() if len(need(previous, m)) == 8})
    swap = dict(zip(sorted(low), sorted(extra), strict=True))
    balance = dict(zip(sorted(low)+far, fresh(4, 2)+fresh(8, 4), strict=True))
    old_label = next(t for t, m in prior.items() if m == old)
    result = {}
    for which, delta, edits in (("original", {}, 0), ("swapped", swap, 6), ("balanced", balance, 18)):
        new = {t: delta.get(m, m) for t, m in prior.items()}
        assert sum(new[t] != m for t, m in prior.items()) == edits
        assert new[old_label] == old and outcome(previous, old) == 4
        assert sorted(Counter(new.values()).values()) == sorted(Counter(prior.values()).values())
        for t, m in new.items():
            assert len(set(m)) == len(m) == 6
            assert m == old or len(set(m) ^ set(old)) == 6
            for job in (previous, changed):
                assert outcome(job, m) == outcome(job, prior[t])
        result[which] = set(new.values())
    return result


def compare(job, old, seen):
    pool = [m for m in job["routes"].values() if m != old]
    assert len(pool) == 19 and len(set(pool)) == job["methods"]-1
    cost = {m: outcome(job, m) for m in set(pool) | {old}}
    better = [m for m in pool if cost[m] < cost[old]]
    assert len(better) == (7 if job["changed"] else 0)
    assert len(set(better)) == (job["better"] if job["changed"] else 0)
    visible = [m for m in better if m in seen]
    # A single draw each. Exposure refers to a move, not its printed label.
    proc = [m if m in visible else old for m in pool]
    facts = [m if m in better else old for m in pool]
    old_gap = paid_gap = charge = 0
    for x, y in product(proc, facts):
        old_gap += (x == old)-(y == old)
        paid_gap += (x == old and cost[y] < cost[x])-(y == old and cost[x] < cost[y])
        charge += cost[x]-cost[y]
    assert paid_gap == old_gap == 19*(len(better)-len(visible))
    assert charge == 2*old_gap
    return dict(cheaper_labels=len(better), exposed_cheaper_labels=len(visible),
                exposed_cheaper_moves=len(set(visible)), old_excess=F(old_gap, 361),
                paid_old_excess=F(paid_gap, 361), mean_charge_gap=F(charge, 361))


def run():
    body = PLAN.read_bytes().replace(b"\r\n", b"\n")
    assert sha256(body).hexdigest() == DIGEST
    groups = json.loads(body)["schedule"]
    assert len(groups) == 3
    table, combinations_checked = {}, 0
    for g in groups:
        core = [r for r in g["sequence"] if r["entries"] == 20]
        menus = {(r["methods"], r["better"], r["changed"]): r for r in core if r["position"] == 0}
        assert len(core) == 16 and len(menus) == 8
        for r in core:
            twin = menus[r["methods"], r["better"], r["changed"]]
            assert all(r[k] == twin[k] for k in ("routes", "initial", "target"))
        for c in (False, True):
            bills = [{t: outcome(menus[n, k, c], v) for t, v in menus[n, k, c]["routes"].items()}
                     for n, k in GRID]
            assert all(x == bills[0] for x in bills)
        for which, seen in practice_variants(g, menus).items():
            for (n, k, c), job in menus.items():
                assert job["routes"] == menus[n, k, not c]["routes"]
                row = compare(job, g["old"], seen)
                assert row == table.setdefault((which, n, k, c), row)
                combinations_checked += 361
                if which == "balanced":
                    assert len(set(job["routes"].values()) & seen) == 2
                if not c:
                    assert row["paid_old_excess"] == row["mean_charge_gap"] == 0
    rows = []
    for which, slope in zip(CONDITIONS, (4, -4, 0), strict=True):
        a, b, c, d = [table[which, n, k, True] for n, k in GRID]
        assert a == c and b == d
        assert b["old_excess"]-a["old_excess"] == F(slope, 19)
        rows.append(dict(practice=which, three_better=a, five_better=b, better_contrast=F(slope, 19),
                         methods_contrast=F(0)))
    assert combinations_checked == 25992
    return dict(plan_sha256=DIGEST, model_calls=0, simulated_only=True, both_goals=True,
                ordered_probe_pairs=combinations_checked, stable_change_in_cost=0, changed=rows)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    output = json.dumps(run(), default=str, sort_keys=True, indent=2)+"\n"
    if sys.argv[1:] == ["--check"]:
        assert (HERE / "exact.json").read_text(encoding="utf-8") == output
        print("Verified all 25,992 ordered probe pairs without model calls.")
    elif len(sys.argv) == 1:
        print(output, end="")
    else:
        raise SystemExit("Use --check or no arguments")
