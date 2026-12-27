"""Exact operating characteristics for scripted search on the public v57 graph."""

import hashlib
import itertools
import json
import math
import sys
from collections import Counter
from fractions import Fraction as F
from pathlib import Path


HERE = Path(__file__).resolve().parent
PLAN = HERE.parents[1] / "release-v57-relay-methods" / "plan.json"
PLAN_HASH = "837eb91f90ba6a08e07d28137bc3680026f6876ffd721dd1e0e3b2b2547e0740"
CELLS = ((8, 3), (8, 5), (16, 3), (16, 5))


def menus():
    raw = PLAN.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(raw).hexdigest() == PLAN_HASH
    histories = json.loads(raw)["schedule"]
    assert len(histories) == 3
    for history in histories:
        old = frozenset(history["old"])
        cells = Counter()
        for item in history["sequence"]:
            if not item["changed"] or item["entries"] != 20:
                continue
            key = item["methods"], item["better"]
            target_change = frozenset(item["initial"]) ^ frozenset(item["target"])
            methods = [frozenset(x) for x in item["routes"].values()]
            states = [target_change ^ move for move in methods]
            old_fix = target_change ^ old
            assert methods.count(old) == 1 and len(old_fix) == 6
            assert Counter(map(len, states)) == {2: 1, 4: 6, 6: 1, 8: 12}
            assert key == (len(set(states)), sum(len(s) < 6 for s in set(states)))
            cells[key] += 1
            yield key, [s for s in states if s != old_fix]
        assert cells == {key: 2 for key in CELLS}


def opportunity(unit):
    """Draw two alternatives without replacement, keep old unless one beats it."""
    rates = {}
    for key, states in menus():
        pool = states if unit == "label" else set(states)
        wins = sum(min(len(x), len(y)) < 6 for x, y in itertools.combinations(pool, 2))
        n, k = (19, 7) if unit == "label" else (key[0] - 1, key[1])
        rate = F(wins, math.comb(len(pool), 2))
        assert rate == 1 - F(math.comb(n-k, 2), math.comb(n, 2))
        assert rates.setdefault(key, rate) == rate
    return [rates[key] for key in CELLS]


def marginal(find, copy):
    # Paired arms independently randomize search. Only procedure can skip it.
    x, y = 1 - (1-copy)*find, 1-find
    up, down = x*(1-y), (1-x)*y
    assert up-down == copy*find
    return down, 1-up-down, up


def summary(signs, index):
    a, b, c, d = (signs[i] for i in index)
    return c-a, d-b, c+d, int(c+d > a+b)


def axis_pass(left, mid, right):
    x, y, high, positive = (a+b+c for a, b, c in zip(left, mid, right, strict=True))
    return min(x, y) >= 0 and x+y > 0 and high > 0 and positive >= 2


def exact(find, copy):
    """Enumerate three independent full histories, counting all orderings."""
    laws = [marginal(r, copy) for r in find]
    scale = math.lcm(*(x.denominator for row in laws for x in row))
    law = [[int(x*scale) for x in row] for row in laws]
    authors = []
    for signs in itertools.product((-1, 0, 1), repeat=4):
        mass = math.prod(law[i][s+1] for i, s in enumerate(signs))
        authors.append((summary(signs, (0, 1, 2, 3)), summary(signs, (0, 2, 1, 3)), mass))
    assert sum(a[-1] for a in authors) == scale**4
    counts = Counter()
    for i, j, k in itertools.combinations_with_replacement(range(81), 3):
        a, b, c = authors[i], authors[j], authors[k]
        times = 1 if i == k else 3 if i == j or j == k else 6
        passed = (axis_pass(a[0], b[0], c[0]), axis_pass(a[1], b[1], c[1]))
        counts[passed] += times*a[2]*b[2]*c[2]
    assert sum(counts.values()) == scale**12
    probs = {key: F(counts[flag], scale**12) for key, flag in (
        ("both", (True, True)), ("methods_only", (True, False)),
        ("cheaper_only", (False, True)), ("neither", (False, False)))}
    if len(set(find)) == 1:
        assert probs["methods_only"] == probs["cheaper_only"]
    a, b, c, d = [copy*r for r in find]
    return dict(search_success=find, mean_old_gap=[a, b, c, d],
                methods_slope=(c+d-a-b)/2, cheaper_slope=(b+d-a-c)/2, pass_probability=probs)


def result():
    assert __debug__
    out = {}
    for unit in ("label", "method"):
        find = opportunity(unit)
        out[unit] = {str(copy): exact(find, copy) for copy in (F(0), F(1, 4))}
    return json.dumps(out, default=str, sort_keys=True, indent=2)+"\n"


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    text = result()
    if sys.argv[1:] == ["--check"]:
        assert text == (HERE / "exact.json").read_text(encoding="utf-8")
        print("All 24 views and four exact synthetic distributions agree.")
    elif len(sys.argv) == 1:
        print(text, end="")
    else:
        raise SystemExit("Expected --check or no arguments")
