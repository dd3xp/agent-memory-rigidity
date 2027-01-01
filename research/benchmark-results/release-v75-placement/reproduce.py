"""Recompute the v75 interaction, paired switches, common costs and all nine gates.

Run with Python 3.10+ from any directory. Uses only the committed public tables.
Each row is a frequency of four costs in facts early, facts near, procedure
early, procedure near order. A means no action. R followed by a fee means
a rejected submission. A missing history has no row at either price.
"""
from collections import Counter
from itertools import product
import json
from math import comb
from pathlib import Path

ROOT = Path(__file__).resolve().parent
N = 256
ARMS = ("facts", "procedure")
POSITIONS = ("early", "near")


def check(ok):
    if not ok:
        raise ValueError("Inconsistent placement totals")


def two_sided(pos, neg):
    n = pos + neg
    return min(1., sum(comb(n, i) for i in range(min(pos, neg) + 1)) * 2 / 2**n)


def compare(x, y):
    joint = [(a, b) for a, b in zip(x, y, strict=True) if a > 0 and b > 0]
    return dict(joint=len(joint), cheaper=sum(a > b for a, b in joint),
                dearer=sum(a < b for a, b in joint), extra_cost=sum(b-a for a, b in joint),
                gain=sum(a == 0 < b for a, b in zip(x, y, strict=True)),
                loss=sum(b == 0 < a for a, b in zip(x, y, strict=True)))


def decode(token):
    if token in ("22", "34"):
        return int(token), 0
    if token == "A":
        return 0, 0
    check(token.startswith("R") and token[1:].isdigit() and int(token[1:]) in range(20, 37, 2))
    return 0, int(token[1:])


def verify_price(price, rows, expected):
    seen, costs, fees = set(), [], []
    for entry in rows:
        values, count = tuple(entry["outcomes"]), entry["n"]
        check(len(values) == 4 and values not in seen and type(count) is int and 0 < count <= N)
        seen.add(values)
        paid, refused = zip(*(decode(v) for v in values), strict=True)
        costs.extend([paid]*count)
        fees.extend([refused]*count)
    check(len(costs) == 253)
    cells = list(zip(*costs, strict=True))
    rejected = list(zip(*fees, strict=True))
    for j, (arm, pos) in enumerate(product(ARMS, POSITIONS)):
        paid = cells[j]
        refused = sum(f > 0 for f in rejected[j])
        old, other = (22, 34) if price == "stable" else (34, 22)
        counts = dict(old=paid.count(old), other=paid.count(other), rejected=refused,
                      absent=paid.count(0)-refused, unknown=0)
        check(expected["arms"][arm][pos] == dict(
            counts=counts, delivered_cost=sum(paid), rejected_cost=sum(rejected[j]),
            optimal=paid.count(22), delivered=len(paid)-paid.count(0)))
    moves = {}
    for i, arm in enumerate(ARMS):
        before, after = cells[i*2:i*2+2]
        moves[arm] = dict(**compare(before, after),
                          optimal_gain=after.count(22)-before.count(22),
                          delivery_gain=before.count(0)-after.count(0))
    check(expected["move_early_to_near"] == moves)
    for j, pos in enumerate(POSITIONS):
        check(expected["procedure_minus_facts"][pos] == compare(cells[j], cells[j+2]))
    common = [r for r in costs if all(r)]
    a, b, c, d = [sum(r[i] for r in common) for i in range(4)]
    totals = dict(n=len(common), early_gap=c-a, near_gap=d-b, self_saving=c-d, facts_saving=a-b)
    check(expected["joint_four"] == totals)
    values = [(d == 22)-(c == 22)-(b == 22)+(a == 22) for a, b, c, d in costs]
    check(sum(values) == expected["optimal_interaction_total"])
    return values, moves, totals


def reproduce(report, paired):
    check(report["study"] == "placement-v75" and report["synthetic"] is False)
    check(set(paired) == {"stable", "changed"})
    changes, moves, fees = verify_price("changed", paired["changed"], report["changed"])
    _, controls, _ = verify_price("stable", paired["stable"], report["stable"])
    m = N-len(changes)
    dist = Counter(changes)
    pos, neg = dist[1]+dist[2], dist[-1]+dist[-2]
    lower = sum(changes)-2*m
    adverse = two_sided(pos, neg+m) if pos > neg+m else 1.
    check(report["primary"] == dict(
        complete=N-m, missing=m, positive=pos, negative=neg, tied=dist[0],
        by_value={str(k): dist[k] for k in range(-2, 3)},
        bounds=[lower/N, (sum(changes)+2*m)/N],
        complete_sign_p=two_sided(pos, neg), adverse_sign_p=adverse))
    gates = dict(
        direction=adverse <= .05, interaction=lower >= 13,
        self_gain=moves["procedure"]["optimal_gain"]-m >= 13,
        facts_not_worse=moves["facts"]["optimal_gain"] >= m and fees["facts_saving"] >= 12*m,
        completion=all(a["delivery_gain"]-m >= -5 for a in moves.values()),
        unchanged_prices=all(min(a["optimal_gain"], a["delivery_gain"])-m >= -5
                             for a in controls.values()),
        joint=fees["n"] >= 231, reuse=fees["early_gap"] > 12*m,
        cost=fees["self_saving"] > 12*m and fees["early_gap"]-fees["near_gap"] > 24*m)
    check(gates == report["gates"] and report["supported"] is all(gates.values()))
    check(report["coverage"]["written"] == N-m and report["coverage"]["unknown_practices"] == m)
    checks = {"practice": 510, "write": 253, "test": 2024}
    usage = report["usage"]
    check(set(usage) == set(checks))
    check(all(usage[k]["attempts"] == v for k, v in checks.items()))
    for phase, ledger in usage.items():
        for field in ("input_tokens", "output_tokens", "reasoning_tokens"):
            check(ledger.get(field + "_unreported", 0) == (m if phase == "practice" else 0))
            check(ledger[field + "_reported"] >= 0)
        check(ledger["output_tokens_reported"] >= ledger["reasoning_tokens_reported"])
    return dict(assigned=N, complete=len(changes), signed_total=sum(changes),
                adverse_p=adverse, common=fees, supported=all(gates.values()))


if __name__ == "__main__":
    print(json.dumps(reproduce(*(json.loads((ROOT/name).read_bytes())
                                 for name in ("counts.json", "paired.json"))), sort_keys=True))
