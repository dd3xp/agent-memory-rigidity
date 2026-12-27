"""Reconcile anonymous v60 counts and the prespecified direction screens.

This cannot authenticate a trace, recover its pairing or inspect private text.
Run with two files (this script and aggregates.json) in the same directory.
"""

import json
from pathlib import Path


KEYS = ("gate-changed-2", "gate-changed-10", "gate-changed-14", "gate-stable-2",
        "listed-changed-2", "listed-changed-10")
ARMS = ("facts", "procedure")
MEASURES = set("standing direct lookup old_after_lookup invalid_open delivery cheaper optimum "
               "opening_loss final_loss completed_cost failed_cost".split())
PAIR = set("plus reverse net costly costly_reverse harm joint joint_gap opening_gap final_gap "
           "facts_only procedure_only neither".split())


def require(ok):
    if not ok:
        raise ValueError("Inconsistent v60 aggregate")


def check_cell(key, row, n):
    gate = key.startswith("gate")
    fee = int(key.rsplit("-", 1)[1])
    changed = "changed" in key
    old = 34 if changed else 22
    visit = 22+fee
    optimum = min(old, visit)
    require(set(row) == {*ARMS, "pairs"})
    for name in ARMS:
        a = row[name]
        require(set(a) == MEASURES)
        require(all(type(x) is int and x >= 0 for x in a.values()))
        direct, opened, fallback = a["direct"], a["lookup"], a["old_after_lookup"]
        delivered, invalid = a["delivery"], a["invalid_open"]
        require(0 <= a["cheaper"] <= delivered - a["standing"] <= n)
        require(direct + fallback == a["standing"] <= delivered <= n-invalid)
        require(fallback <= opened and a["optimum"] <= delivered)
        require(a["completed_cost"] % 2 == 0 and a["completed_cost"] >= delivered*optimum)
        if gate:
            require(direct + opened + invalid == n)
            require(a["failed_cost"] == (n-delivered-invalid)*fee)
            require(a["opening_loss"] == direct*(old-optimum) + opened*(visit-optimum))
            paid_loss = a["opening_loss"] - (n-delivered-invalid)*(visit-optimum)
            require(a["final_loss"] >= fallback*(old-22))
        else:
            require(opened == a["failed_cost"] == a["opening_loss"] == 0)
            paid_loss = 0
        require(a["completed_cost"] == delivered*optimum + paid_loss + a["final_loss"])
        if visit > old:
            require(a["cheaper"] == 0 and a["optimum"] == direct)
        else:
            require(a["optimum"] <= a["cheaper"])
            if fee == 10:  # every rate is even, 32 is the only attainable bill below 34
                require(a["optimum"] == a["cheaper"])

    f, p, c = row["facts"], row["procedure"], row["pairs"]
    require(set(c) == PAIR and all(type(x) is int for x in c.values()))
    signed = {"net", "harm", "joint_gap", "opening_gap", "final_gap"}
    require(all(0 <= c[k] <= n for k in PAIR - signed))
    require(c["joint"]+c["facts_only"]+c["procedure_only"]+c["neither"] == n)
    for arm, other, sign, cost, side in ((p, f, "plus", "costly", "procedure_only"),
                                         (f, p, "reverse", "costly_reverse", "facts_only")):
        require(c["joint"] + c[side] == arm["delivery"])
        alternatives = other["lookup"] if gate else other["delivery"] - other["direct"]
        require(arm["direct"]+alternatives-n <= c[sign] <= min(arm["direct"], alternatives))
        require(arm["direct"]+other["cheaper"]-n <= c[cost] <= min(c[sign], other["cheaper"]))
    require(c["net"] == c["plus"] - c["reverse"] and c["harm"] == c["costly"] - c["costly_reverse"])
    require(c["costly"]+c["costly_reverse"] <= c["joint"])
    require(c["joint_gap"] == c["opening_gap"] + c["final_gap"])
    if not gate:
        require(c["opening_gap"] == 0)
    eligible = lambda a: a["invalid_open"] == 0 if gate else a["delivery"] == n
    if eligible(f) and eligible(p):
        require(c["net"] == p["direct"] - f["direct"])
    if c["joint"] == n:
        for left, right in (("completed_cost", "joint_gap"), ("opening_loss", "opening_gap"),
                            ("final_loss", "final_gap")):
            require(c[right] == p[left] - f[left])


def verify(result):
    require(set(result) == {"candidates", "retained", "pairs", "cells", "contrasts"})
    n = result["retained"]
    require(type(n) is int and 2 <= n <= result["candidates"] == 8 and result["pairs"] == n*6)
    rows, deltas = result["cells"], result["contrasts"]
    require(set(rows) == set(KEYS) and set(deltas) == {"net", "harm"})
    for key in KEYS:
        check_cell(key, rows[key], n)
    low, high, _, _, both_low, both_high = [rows[k] for k in KEYS]
    for endpoint, summaries in deltas.items():
        g = high["pairs"][endpoint] - low["pairs"][endpoint]
        l = both_high["pairs"][endpoint] - both_low["pairs"][endpoint]
        require(set(summaries) == {"gate", "listed", "gap"})
        for axis, expected in (("gate", g), ("listed", l), ("gap", g-l)):
            h = summaries[axis]
            require(set(h) == {"positive", "negative", "zero", "net"})
            require(all(type(x) is int for x in h.values()))
            pos, neg = h["positive"], h["negative"]
            require(min(pos, neg, h["zero"]) >= 0 and pos+neg+h["zero"] == n)
            width = 4 if axis == "gap" else 2
            require(pos-width*neg <= h["net"] == expected <= width*pos-neg)
    complete = n == 8 and all(not row[arm]["invalid_open"] for row in (low, high) for arm in ARMS)
    listed_ok = both_low["pairs"]["joint"] == both_high["pairs"]["joint"] == n
    joint = low["pairs"]["joint"] == high["pairs"]["joint"] == n

    def screen(sign):
        a = deltas["net"]["gate"]
        positive, negative = (a["positive"], a["negative"]) if sign == 1 else (a["negative"], a["positive"])
        initial = (complete and positive >= 3 and positive > negative and
                   sign*a["net"] > 0 and sign*high["pairs"]["net"] > 0)
        specific = initial and listed_ok and sign*deltas["net"]["gap"]["net"] > 0
        financial = (initial and joint and sign*high["pairs"]["harm"] > 0 and
                     sign*deltas["harm"]["gate"]["net"] > 0)
        return dict(search=initial, specific=specific, economic=financial,
                    specific_and_economic=specific and financial)

    return dict(admitted=n, eligible=complete, forward=screen(1), reverse=screen(-1))


if __name__ == "__main__":
    print(json.dumps(verify(json.loads(Path(__file__).with_name("aggregates.json").read_bytes()))))
