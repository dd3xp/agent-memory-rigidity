"""Offline test of a price cue on disposable matrix fixtures, without agent results."""
from collections import Counter
import json

from research import matrix_holdout as holdout
from rigidity_benchmark import continuity76_design as design
from rigidity_benchmark import structure72_design as domain_rules
from rigidity_benchmark.schedule_offers import require


def quotes(domain, job):
    rows = job[design.FIELDS[domain]]
    table = {(x, y): fee for x, y, fee in rows}
    require(len(table) == len(rows))
    return table


def options(domain, practice, current):
    """Find the two feasible actions using availability and precedence alone."""
    first, second = (quotes(domain, job) for job in practice)
    prior = first | second
    require(prior == second | first and prior.keys() == current.keys())
    # The geometry and precedence constraints are common to practice and test.
    plans = {}
    for plan in domain_rules.candidates(domain, practice[0]):
        units = domain_rules.units(domain, plan)
        if current.keys() >= set(units):
            plans["".join(plan)] = units
    require(len(plans) == 2)
    old, = (p for p, u in plans.items() if first.keys() >= set(u))
    rival, = (p for p in plans if p != old)
    require(second.keys() >= set(plans[old]) and not second.keys() >= set(plans[rival]))
    return prior, plans, old, rival


def choose(domain, practice, current):
    """Given the quote tables, compare one fee to its own previous value."""
    prior, plans, old, rival = options(domain, practice, current)
    middle = plans[rival][2]
    return rival if current[middle] < prior[middle] else old


def audit(domain, practice, job):
    """Score the cue and a local reference against the full fee minimum."""
    current = quotes(domain, job)
    guess = choose(domain, practice, current)
    costs = domain_rules.feasible(domain, job)
    require(len(costs) == len(set(costs.values())) == 2 and guess in costs)
    first = {p: current[domain_rules.units(domain, p)[0]] for p in costs}
    require(len(set(first.values())) == 2)
    local = min(first, key=first.get)
    best = min(costs, key=costs.get)
    return dict(cases=1, first_fee=int(local == best), relative_middle=int(guess == best))


def screen(domain):
    """Reuse the published capacity examples. No formal draw or decision rule."""
    blocked = holdout.exclusions(domain)
    counts = {v: {p: Counter() for p in ("original", "discount")} for v in design.PRIORITY}
    retained = 0
    for i in range(1, 769):
        family = design.make_family(domain, "disposable-matrix-continuity-fixtures-v1", i)
        if not holdout.accept(domain, family, blocked):
            continue
        for variant, pair in family["tests"].items():
            for price, job in zip(("original", "discount"), pair, strict=True):
                counts[variant][price].update(audit(domain, family["practice"], job))
        retained += 1
        if retained == 384:
            break
    require(retained == 384)
    return counts


if __name__ == "__main__":
    print(json.dumps({domain: screen(domain) for domain in design.FIELDS}, sort_keys=True))
