"""Synthetic example where every pair of conditions has the same price table."""

from collections import Counter
from itertools import combinations, permutations, product
import json

from . import openness47_design as h
from .awm64_design import replica
from .price44_request import execute_plan
from .rule_action_triples import CELLS, FRAME, ROLES, analyze, layout, roles
from .rule_actions import ARMS, _check, practice


def _action(job, fee):
    match = min(bits for bits, cost in h.feasible(job).items() if cost == fee)
    return execute_plan(job, match, "submitted")


def build(parity):
    """Counterexample on eight authentic public geometries, without agent responses."""
    _check(parity in (0, 1))
    table = [bits for bits in product((0, 1), repeat=3) if sum(bits) % 2 == parity]
    panel = []
    for i, (g, bits) in enumerate(zip(replica()["schedule"][:8], product((False, True), repeat=3), strict=True)):
        reverse, larger, first = bits
        practice_jobs = practice(g, reverse_price=reverse, larger_a=larger, first_b=first)
        old = [_action(job, min(h.feasible(job).values())) for job in practice_jobs]
        cells = {}
        for width, flip in CELLS:
            job = h.task(g, item=dict(width=width, changed=flip))
            best = _action(job, min(h.feasible(job).values()))
            decisions = {arm: best for arm in ARMS}
            if width > 2:
                index = (i + 2 * (width == 16) + (reverse != flip)) % 4
                x, y, z = table[index]
                role = roles(g, job)
                decisions[role["dear"]] = _action(job, 34 if x else 22)
                decisions[role["cheap"]] = _action(job, 26 if y else 22)
                decisions["facts"] = _action(job, 26 if z else 22)
            cells[width, flip] = decisions
        panel.append((g, bits, old, cells))
    return panel


def pair_margins(panel):
    """All 21 arm pairs at each width and price, including zero-cost differences."""
    result = Counter()
    for g, bits, _, cells in panel:
        for (width, flip), actions in cells.items():
            for a, b in combinations(ARMS, 2):
                x, y = actions[a], actions[b]
                result[width, flip == bits[0], flip, a, b,
                       x["delivered"], x["cost"], y["delivered"], y["cost"]] += 1
    return result


def allocation_check(group):
    """Condition on any one role. The remaining two positions swap as a block."""
    frames = {k: FRAME[i%7:] + FRAME[:i%7] for i, k in enumerate(CELLS)}
    draws = list(permutations(ROLES))
    designs = [layout(group, frames, d) for d in draws]
    checks = 0
    for held in ROLES:
        for pos in range(3):
            first, second = [designs[i] for i, d in enumerate(draws) if d[pos] == held]
            for k in CELLS:
                role = roles(group, h.task(group, item=dict(width=k[0], changed=k[1])))
                left, right = [v for name, v in role.items() if name != held]
                swap = {left: right, right: left}
                _check(tuple(swap.get(a, a) for a in first[k]) == second[k])
                checks += 1
    return checks


def qualify():
    even, odd = build(0), build(1)
    a, b = analyze(even), analyze(odd)
    _check(pair_margins(even) == pair_margins(odd))
    _check(a["contrasts"] == b["contrasts"] and a["single"] == b["single"])
    _check(a["tests"]["tails"]["direction"] == b["tests"]["tails"]["direction"])
    _check(not a["same_job_screen"] and b["same_job_screen"])

    def report(x):
        row = x["multi"]
        keys = ("only_dear", "only_facts", "only_cheap", "all_delivered", "direction", "dear_bill",
                "dear_joint", "opt_to_dear", "dear_to_opt", "jobs")
        return dict(observed={k: row[k] for k in keys}, tests=x["tests"], screen=x["same_job_screen"])

    return dict(kind="synthetic_only", model_calls=0, histories_per_example=8,
                layouts=len(list(permutations(ROLES))),
                conditional_swaps_checked=sum(allocation_check(g) for g, *_ in odd),
                matched_pair_observations=sum(pair_margins(even).values()),
                same_all_pair_price_tables=True, separate=report(a), aligned=report(b))


if __name__ == "__main__":
    print(json.dumps(qualify(), indent=2, sort_keys=True))
