"""Directional action comparisons for complete matched demonstration cells."""

from collections import Counter
from fractions import Fraction

from . import openness47_design as base
from .openness47_score import verify
from .rule_actions import ARMS, _check, endpoints


def _contrast(ratings, plans, expensive, optimal, left, right):
    """Signed change from the left exposure to the right exposure."""
    a, b = ratings[left], ratings[right]
    x, y = plans[left], plans[right]
    joint = a["delivered"] and b["delivered"]
    return dict(net=int(y == expensive)-int(x == expensive),
                to_expensive=int(y == expensive and x != expensive),
                away_from_expensive=int(x == expensive and y != expensive),
                optimal_to_expensive=int(x == optimal and y == expensive),
                expensive_to_optimal=int(x == expensive and y == optimal),
                joint=int(joint), paid_gap=b["price"]-a["price"] if joint else 0,
                delivery_gain=int(b["delivered"])-int(a["delivered"]))


def compare(group, job, records):
    """Require observed terminal rows. Never fill in a transport gap as no action."""
    _check(set(records) == set(ARMS) and all(isinstance(x, dict) for x in records.values()))
    ratings = {arm: verify(row, job) for arm, row in records.items()}
    plans = {arm: row["plan"] for arm, row in records.items()}
    a, b = endpoints(group)
    costs = base.feasible(job)
    _check(len(costs) in base.WIDTHS and a in costs)
    summary = {k: dict(delivery=int(r["delivered"]), paid=r["price"], absent=int(r["absent"]))
               for k, r in ratings.items()}
    if len(costs) == 1:
        return dict(arms=summary, comparisons=None)
    _check({costs[a], costs[b]} == {22, 34} and set(costs.values()) <= set(range(22, 35)))
    cheap, dear = ("A", "B") if costs[a] < costs[b] else ("B", "A")
    exp, opt = (b, a) if dear == "B" else (a, b)

    def diff(left, right):
        return _contrast(ratings, plans, exp, opt, left, right)

    values = {m: diff(m+"_"+cheap, m+"_"+dear) for m in ("action", "header", "full")}
    values["dear_vs_facts"] = diff("facts", "action_"+dear)
    values["facts_vs_cheap"] = diff("action_"+cheap, "facts")
    _check(values["action"]["net"] == values["dear_vs_facts"]["net"] + values["facts_vs_cheap"]["net"])
    return dict(arms=summary, comparisons=values)


def block_tail(deltas):
    """One whole action-pair swap per eligible history under a sharp null."""
    deltas = tuple(deltas)
    _check(all(type(v) is int and -6 <= v <= 6 for v in deltas))
    counts = Counter({0: 1})
    for d in deltas:
        updated = Counter()
        for current, n in counts.items():
            updated[current+d] += n
            updated[current-d] += n
        counts = updated
    total = 2**len(deltas)
    _check(sum(counts.values()) == total)
    extreme = sum(n for x, n in counts.items() if x >= sum(deltas))
    return dict(writers=len(deltas), informative=sum(d != 0 for d in deltas),
                net=sum(deltas), right=str(Fraction(extreme, total)) if deltas else None)
