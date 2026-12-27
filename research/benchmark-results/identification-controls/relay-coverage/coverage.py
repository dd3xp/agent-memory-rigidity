"""Enumerate menu coverage using the public v59 graph. No private inputs required."""

from collections import Counter
from fractions import Fraction
from functools import lru_cache
from itertools import combinations
import json
from pathlib import Path


BOXES = frozenset("ABCDEFGHIJKL")
WIDTHS = (2, 4, 6)
POOLS = (7, 21, 24)
DRAWN = (6, 20, 19)


def check(ok):
    if not ok:
        raise ValueError("Incompatible relay geometry")


def subsets(xs, size):
    return map(frozenset, combinations(sorted(xs), size))


def preserved(move, current, competitors):
    # Match letters by side of the assigned state, not alphabetical order.
    for side in (current, BOXES-current):
        a, b = (x & side for x in competitors)
        check(len(a) == len(b) == 1)
        if bool(move & a) != bool(move & b):
            return False
    return True


@lru_cache(None)
def pools(initial, selected, target, competitors):
    current = initial ^ selected
    bins = {k: set() for k in WIDTHS}
    for move in subsets(BOXES, 6):
        if move == selected or len(initial ^ move) != 6:
            continue
        cost = len(initial ^ move ^ target)
        if cost in bins and preserved(move, current, competitors):
            bins[cost].add(move)
    check(tuple(map(len, bins.values())) == POOLS)
    return {k: frozenset(v) for k, v in bins.items()}


def graph(group, r):
    initial, target = map(frozenset, (r["initial"], r["target"]))
    selected = frozenset(r["routes"][r["selected"]])
    current = initial ^ selected
    fixes = tuple(map(frozenset, group["fixes"]))
    correct, old = current ^ target, fixes[group["role"]]
    check(correct == fixes[r["goal"]] and selected == frozenset(group["old"]))
    competitors = tuple(x for x in fixes if x != correct)
    eligible = pools(initial, selected, target, competitors)
    visible = frozenset(r["routes"][r["rival"]])
    hidden = initial ^ target ^ fixes[3-r["goal"]-r["visible"]]
    check(visible == initial ^ target ^ fixes[r["visible"]])
    fillers = frozenset(frozenset(v) for k, v in r["routes"].items() if k not in (r["selected"], r["rival"]))
    check(len(fillers) == 45 and {visible, hidden, selected}.isdisjoint(set().union(*eligible.values())))
    check(tuple(len(fillers & eligible[k]) for k in WIDTHS) == DRAWN)
    return dict(current=current, correct=correct, old=old, delta=initial ^ target,
                visible=visible, hidden=hidden, fillers=fillers, eligible=eligible)


def coverage(g, wrong):
    """Hold a rejected correction fixed. How often would a redrawn menu fit it?"""
    check(wrong <= BOXES and wrong != g["correct"])
    move = g["delta"] ^ wrong
    fits_pool = move in g["eligible"].get(len(wrong), ())
    probability = Fraction(0)
    if fits_pool:
        probability = Fraction(len(g["fillers"] & g["eligible"][len(wrong)]), len(g["eligible"][len(wrong)]))
    return int(move in g["fillers"]), int(move == g["visible"]), int(move == g["hidden"]), probability


def matched(g, wrong):
    """Hold the menu fixed and enumerate wrong sets at three conditioning depths."""
    check(wrong <= BOXES and wrong != g["correct"])
    counters = [Counter() for _ in range(3)]
    for choice in subsets(BOXES, len(wrong)):
        if choice == g["correct"]:
            continue
        hits = coverage(g, choice)
        for i, mask in enumerate((g["correct"], g["current"], g["old"])):
            if len(choice & mask) != len(wrong & mask):
                break
            counters[i].update(dict(total=1, filler=hits[0], visible=hits[1], hidden=hits[2]))
    check(all(c["total"] > 0 for c in counters))
    return counters


def audit(plan):
    check(plan["study"] == "release-v59-relay-rival")
    boards = {}
    for group in plan["schedule"]:
        for row in group["sequence"]:
            g = graph(group, row)
            key = (group["block"], row["goal"])
            card = (g["current"], g["correct"], g["fillers"], g["eligible"])
            check(boards.setdefault(key, card) == card)
    check(len(boards) == 6)
    return dict(distinct_draws=len(boards), costs=list(WIDTHS), eligible=list(POOLS), sampled=list(DRAWN),
                inclusion=[str(Fraction(k, n)) for k, n in zip(DRAWN, POOLS, strict=True)])


if __name__ == "__main__":
    source = Path(__file__).resolve().parents[2]/"release-v59-relay-rival"/"plan.json"
    print(json.dumps(audit(json.loads(source.read_bytes())), indent=2, sort_keys=True))
