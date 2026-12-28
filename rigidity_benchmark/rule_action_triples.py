"""Same-job diagnostics for the proposed paired practice experiment.

Only a design and a read-only statistic. Delivery, original inputs and unbiased
allocation require independent verification before any observational use.
"""

from collections import Counter
from fractions import Fraction
from itertools import product

from . import openness47_design as h
from .rule_action_scores import block_tail, compare
from .rule_actions import ARMS, _check, endpoints, materials, practice


ROLES = ("dear", "cheap", "facts")
POSITIONS = ("one", "two", "three")
FRAME = POSITIONS + ARMS[3:]
CELLS = tuple(product(h.WIDTHS, (False, True)))
MATCH = ("only_dear", "only_cheap", "only_facts")


def roles(group, job):
    """Assign by current price, never by old cost, old success or a test response."""
    a, b = endpoints(group)
    costs = h.feasible(job)
    if len(costs) == 1:
        # B is infeasible here. These two controls are excluded from the tests.
        _check(set(costs) == {a})
        dear, cheap = "B", "A"
    else:
        _check({costs[a], costs[b]} == {22, 34} and
               all(22 < cost < 34 for k, cost in costs.items() if k not in (a, b)))
        dear, cheap = ("A", "B") if costs[a] > costs[b] else ("B", "A")
    return dict(dear="action_"+dear, cheap="action_"+cheap, facts="facts")


def layout(group, frames, draw):
    """Use one uniform permutation for all eight jobs of a writer.

    Freeze all frames without knowing the permutation. Conditional on any
    third role's position, the other two positions admit one fair block swap.
    """
    _check(type(draw) is tuple and sorted(draw) == sorted(ROLES) and set(frames) == set(CELLS))
    assigned = dict(zip(POSITIONS, draw, strict=True))
    orders = {}
    for cell, frame in frames.items():
        width, flip = cell
        _check(type(width) is int and type(flip) is bool and sorted(frame) == sorted(FRAME))
        role = roles(group, h.task(group, item=dict(width=width, changed=flip)))
        order = tuple(role[assigned[k]] if k in assigned else k for k in frame)
        _check(sorted(order) == sorted(ARMS))
        orders[cell] = order
    return orders


def _row(group, job, records):
    values = compare(group, job, records)
    diffs = values["comparisons"]
    if diffs is None:
        return values, None
    rates = h.feasible(job)
    labels = []
    mapping = roles(group, job)
    for name in (mapping[key] for key in ROLES):
        price = rates.get(records[name]["plan"])
        labels.append({22: "O", 34: "D"}.get(price, "M" if price is not None else "X"))
    triple = "".join(labels)
    flags = dict(zip(MATCH, (int(triple == goal) for goal in ("DOO", "ODO", "OOD")), strict=True))
    return values, dict(**flags, only_cheap_optimal=int(triple == "DOD"),
                        only_dear_optimal=int(triple == "ODD"), only_facts_optimal=int(triple == "DDO"),
                        all_delivered=int("X" not in triple), includes_other=int("M" in triple),
                        direction=diffs["action"]["net"], dear_bill=diffs["dear_vs_facts"]["paid_gap"],
                        dear_joint=diffs["dear_vs_facts"]["joint"],
                        opt_to_dear=diffs["dear_vs_facts"]["optimal_to_expensive"],
                        dear_to_opt=diffs["dear_vs_facts"]["expensive_to_optimal"])


def _aggregate(values):
    result = Counter()
    for value in values:
        result.update(value)
    return dict(jobs=len(values), **result)


def _tests(writers):
    if not writers:
        return None
    checks = {"direction": block_tail(row["direction"] for row in writers)}
    for k in MATCH[1:]:
        checks["versus_"+k.removeprefix("only_")] = block_tail(
            r["only_dear"] - r[k] for r in writers)
    # Intersection-union screen. Each exchange has its own conditioning set.
    worst = max(Fraction(t["right"]) for t in checks.values())
    return dict(tails=checks, largest_tail=str(worst), all_within_reference=worst <= Fraction(1, 20))


def analyze(candidates):
    """Eight preassigned distinct sheets. No replacement or partial post-test deletion.

    Supply (group, (reverse_price, larger_a, first_b), old_answers, test_cells)
    for each. Missing practice success requires zero test cells. An unobserved
    test position prevents calculation. A terminal invalid action is observed.
    """
    _check(len(candidates) == 8 and len({g["owner"] for g, *_ in candidates}) == 8)
    _check({bits for _, bits, *_ in candidates} == set(product((False, True), repeat=3)))
    blocks, single, pairs, stratified = [], [], [], {}
    for g, bits, old, test in candidates:
        reverse, larger, first = bits
        jobs = practice(g, reverse_price=reverse, larger_a=larger, first_b=first)
        if materials(g, jobs, old) is None:
            _check(test == {})
            continue
        _check(set(test) == set(CELLS))
        within = []
        for width, flip in CELLS:
            task = h.task(g, item=dict(width=width, changed=flip))
            result, row = _row(g, task, test[width, flip])
            if width == 1:
                _check(row is None)
                single.append(result["arms"])
                continue
            pairs.append(result["comparisons"])
            label = "stable" if reverse == flip else "repriced"
            stratified.setdefault(f"{width}-{label}", []).append(row)
            within.append(row)
        _check(len(within) == 6)
        blocks.append(_aggregate(within))

    contrasts = {}
    if pairs:
        contrasts = {k: _aggregate([item[k] for item in pairs]) for k in pairs[0]}
    tests = _tests(blocks)
    total = _aggregate([row for rows in stratified.values() for row in rows])
    screen = None
    if tests:
        screen = bool(tests["all_within_reference"] and total["opt_to_dear"] > total["dear_to_opt"]
                      and total["dear_bill"] > 0)
    return dict(assigned=8, eligible=len(blocks), unmatched=8-len(blocks), multi=total,
                by_condition={k: _aggregate(v) for k, v in stratified.items()}, contrasts=contrasts,
                single={k: _aggregate([item[k] for item in single]) for k in ARMS},
                tests=tests, same_job_screen=screen)
