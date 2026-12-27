"""Audit anonymous v58 totals without importing the executor or reading decisions.

The four histories form two blocks of two. Test whether the published sign
counts admit a common set of signed differences. This can reject aggregates
that pass separate range checks. It cannot authenticate individual choices.
"""

from functools import lru_cache
from itertools import product
import json
from pathlib import Path


ARMS = ("procedure", "facts")
OUTCOMES = ("old", "vs_cheaper", "paid_old")
OPEN = tuple(product((16, 40), (1, 8)))
FIELDS = set(("valid old delivered stale missing_dispatch missing_fix invalid_dispatch invalid_fix "
              "wrong_fix best_route regret optimal work failed_work vs_cheaper paid_old "
              "stale_vs_success stale_both_failed lower only joint_work joint_regret assigned "
              "expensive exact_old old_failure old_overlap valid_corrections").split())


def check(condition):
    if not condition:
        raise ValueError("Inconsistent balanced relay table")


def count(x):
    return type(x) is int and x >= 0


def side(a, n, changed, assigned, joint):
    check(set(a) == FIELDS and all(count(x) for x in a.values()))
    valid, ok, old = a["valid"], a["delivered"], a["old"]
    best, expensive, opt = a["best_route"], a["expensive"], a["optimal"]
    check(a["assigned"] == (n if assigned else 0))
    check(valid+a["missing_dispatch"]+a["invalid_dispatch"] == n)
    check(a["valid_corrections"] == ok+a["wrong_fix"] == valid-a["missing_fix"]-a["invalid_fix"])
    check(opt <= ok == joint+a["only"] and opt <= best and best-opt <= valid-ok)
    check(a["stale"] == a["stale_vs_success"]+a["stale_both_failed"])
    check(a["stale"] <= a["old_failure"] <= min(a["exact_old"], a["wrong_fix"]))
    check(a["exact_old"] <= a["valid_corrections"])
    check(4*a["exact_old"] <= a["old_overlap"] <= 4*a["valid_corrections"])
    check(a["paid_old"] <= min(joint, a["vs_cheaper"]) and a["vs_cheaper"] <= old)
    # Exact copies on successful trials require the stable old prefix.
    if changed:
        check(a["old_failure"] == a["exact_old"])
    else:
        check(a["old_failure"] == a["vs_cheaper"] == 0)
        check(a["exact_old"]-opt <= a["wrong_fix"] and opt <= a["exact_old"])
    # Any valid transfer costs two. A rejected set of boxes is still charged.
    copies = a["exact_old"] if changed else a["exact_old"]-opt
    check(0 <= a["failed_work"]-2*(valid-ok)-4*copies <= 12*(a["wrong_fix"]-copies))
    if assigned:
        check(valid == n == best and old == expensive == 0)
        check(a["stale"] == a["old_failure"] and a["exact_old"] == (a["stale"] if changed else ok))
    elif changed:
        check(valid == best+old+expensive and a["stale"] <= old)
    else:
        check(valid == best+expensive and old == best)
    # Delivered work is a mix of the best price, old price and high price.
    base = 4 if changed and not assigned else 6
    check(a["regret"] == (8-base)*expensive+(6-base)*old)
    excess = a["work"]-base*ok
    check(0 <= a["joint_regret"] <= excess <= a["regret"])
    check(a["joint_work"] == base*joint+a["joint_regret"])
    check(excess-a["joint_regret"] <= (8-base)*a["only"])
    check(all(a[k] % 2 == 0 for k in ("work", "joint_regret")))
    high_paid = (excess-(6-base)*(ok-opt))//2
    check(0 <= high_paid <= min(expensive, ok-opt))
    check(0 <= ok-opt-high_paid <= (0 if assigned else old-a["stale"]))


def cell(r, n):
    check(set(r) == set("methods cheaper layout entries changed n procedure facts joint neither ties paid_gap".split()))
    check(all(count(r[k]) for k in "n methods cheaper layout entries joint neither ties".split()))
    check(r["n"] == n and type(r["changed"]) is bool)
    assigned = r["entries"] == 1
    check(r["entries"] == (1 if r["methods"] == 1 else 47))
    check(r["cheaper"] == (r["layout"] if r["changed"] else 0))
    p, f, j = r["procedure"], r["facts"], r["joint"]
    for a, b in ((p, f), (f, p)):
        side(a, n, r["changed"], assigned, j)
        check(a["stale_vs_success"] <= b["only"] and a["stale_both_failed"] <= r["neither"])
        check(a["paid_old"] <= b["lower"] and a["vs_cheaper"]-a["paid_old"] <= n-j)
        if r["cheaper"]:
            check(max(0, a["old"]+b["best_route"]-n) <= a["vs_cheaper"] <= b["best_route"])
    check(j+p["only"]+f["only"]+r["neither"] == n)
    check(p["lower"]+f["lower"]+r["ties"] == j)
    gap = p["joint_work"]-f["joint_work"]
    check(r["paid_gap"] is None if not j else type(r["paid_gap"]) is int and r["paid_gap"] == gap)
    bound = 0 if assigned else 4 if r["changed"] else 2
    check(2*f["lower"]-bound*p["lower"] <= gap <= bound*f["lower"]-2*p["lower"])


def signs(xs):
    return tuple(sum((x > 0)-(x < 0) == sign for x in xs) for sign in (1, 0, -1))


@lru_cache(None)
def possible(n, blocks, total):
    """Either two or one histories can be admitted from a given block."""
    check(1 <= blocks <= 2 and blocks <= n <= 2*blocks)
    split = n if blocks == 1 else n-1 if n <= 3 else 2
    return {(signs(xs), signs((sum(xs[:split]), sum(xs[split:]))[:blocks]))
            for xs in product(range(-4, 5), repeat=n) if sum(xs) == total}


def contrast(record, rows, metric, order, n, blocks):
    check(set(record) == set("numerator denominator endpoints fixed history_signs block_signs rising".split()))
    first, second, third, fourth = (rows[i]["procedure"][metric]-rows[i]["facts"][metric] for i in order)
    lo, hi = first+second, third+fourth
    fixed = [third-first, fourth-second]
    check(all(type(x) is int for x in (record["numerator"], record["denominator"], *record["fixed"], *record["endpoints"])))
    check(record["fixed"] == fixed and record["endpoints"] == [lo, hi])
    check(record["numerator"] == hi-lo and record["denominator"] == 2*n)
    h, b = tuple(record["history_signs"]), tuple(record["block_signs"])
    check(all(map(count, h+b)) and (h, b) in possible(n, blocks, hi-lo))
    rising = n == 4 and h[0] >= 3 and b[0] == 2 and min(fixed) >= 0 and hi > max(0, lo)
    check(record["rising"] is rising)
    return rising


def verify(data):
    check(set(data) == set("admissions cells comparisons estimate pairs stop_counts training".split()))
    n, training = data["admissions"], data["training"]
    check(count(n) and 2 <= n <= 4 and data["estimate"] is True)
    check(count(data["pairs"]) and data["pairs"] == 10*n)
    check(set(training) == set("practice delivered notes old_successes".split()) and all(map(count, training.values())))
    check(n <= training["notes"] <= 4 and n <= training["old_successes"] == training["delivered"] <= 8)
    check(training["practice"] == 8 and training["delivered"] <= 2*(4-training["notes"]+n))
    grid = {}
    for r in data["cells"]:
        cell(r, n)
        grid[r["methods"], r["layout"], r["changed"]] = r
    check(len(data["cells"]) == 10 and set(grid) == {(*k, c) for k in (*OPEN, (1, 0)) for c in (True, False)})
    complete = n == 4 and all(r[a]["valid"] == n for r in grid.values() for a in ARMS)
    check(len(data["comparisons"]) == 2)
    blocks = sum(data["comparisons"][0]["changed"]["old"]["block_signs"])
    qualified = []
    for axis, comp in zip(("methods", "cheaper"), data["comparisons"], strict=True):
        check(set(comp) == set("axis complete stable changed adjusted forward".split()))
        check(comp["axis"] == axis and comp["complete"] is complete)
        order = (0, 1, 2, 3) if axis == "methods" else (0, 2, 1, 3)
        for goal in ("stable", "changed"):
            check(set(comp[goal]) == set(OUTCOMES))
            rows = [grid[(*k, goal == "changed")] for k in OPEN]
            rising = [contrast(comp[goal][m], rows, m, order, n, blocks) for m in OUTCOMES]
        adjustment = comp["changed"]["old"]["numerator"]-comp["stable"]["old"]["numerator"]
        check(type(comp["adjusted"]) is int and comp["adjusted"] == adjustment)
        qualified.append(complete and adjustment > 0 and all(rising[:2]))
        check(comp["forward"] is qualified[-1])
    check(data["stop_counts"] is (not any(qualified)))


if __name__ == "__main__":
    verify(json.loads(Path(__file__).with_name("aggregates.json").read_bytes()))
    print("Balanced relay totals and direction checks passed.")
