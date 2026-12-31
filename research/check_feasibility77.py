"""Rebuild all solutions from the visible rows, including unsuccessful submissions.

Run from the project root with python -B -m research.check_feasibility77.
The fixtures have no model responses and are reserved for offline checks.
"""
from collections import Counter
from itertools import permutations, product
import json

from research.build_reuse import canonical, digest
from research import matrix_holdout
from rigidity_benchmark import feasibility77_design as design
from rigidity_benchmark import feasibility77_request as interface


def check(ok, label):
    if not ok:
        raise ValueError(label)


def price_keys(domain, family):
    """Two practices and two distinct price sheets, re-used across the two timetables."""
    jobs = [*family["practice"], *family["tests"][0]]
    return {matrix_holdout.key(domain, interface.project(domain, job)) for job in jobs}


def lookup(domain, job):
    key = {"route": "arcs", "schedule": "offers"}[domain]
    rows = job[key]
    table = {(x, y): (p, t) for x, y, p, t in rows}
    check(len(table) == len(rows), "duplicate offer")
    check(all(type(p) is int and 5 <= p <= 35 and type(t) is int and 3 <= t <= 17
              for p, t in table.values()), "value out of range")
    check(type(job["limit"]) is int and job["limit"] > 0, "invalid deadline")
    return table


def enumerate_job(domain, job, counts):
    """Use no candidate list, execution rule or cost calculation from the generator."""
    table = lookup(domain, job)
    if domain == "route":
        orders = product(*job["layers"])
    else:
        orders = permutations(job["jobs"])
    accepted, static, cheap_illegal = {}, {}, False
    for order in orders:
        if domain == "route":
            path = ["S", *order, "T"]
            legs = list(zip(path[:-1], path[1:], strict=True))
            respects = True
        else:
            legs = list(enumerate(order, 1))
            pos = {v: i for i, v in enumerate(order)}
            respects = all(pos[x] < pos[y] for x, y in job["before"])
        quotes = [table.get(k, (None, None)) for k in legs]
        bill = [p for p, _ in quotes]
        cost = sum(p for p in bill if p is not None)
        minutes = None if None in bill else sum(t for _, t in quotes)
        in_time = minutes is not None and minutes <= job["limit"]
        delivered = respects and in_time
        result = interface.execute(domain, job, dict(order=list(order)), "completed")
        check((result["delivered"], result["cost"], result["charges"], result["totals"]["minutes"])
              == (delivered, cost, bill, minutes), "executor disagrees")
        counts["submissions"] += 1
        if not respects and in_time and cost < 88:
            cheap_illegal = True
        if respects and minutes is not None:
            static[order] = cost
            if in_time:
                accepted[order] = (cost, minutes, legs)
    check(len(static) == 8, "static options")
    check(accepted and min(static.values()) < min(x[0] for x in accepted.values()),
          "cheapest plan must miss deadline")
    return accepted, min(static.values()), cheap_illegal


def check_visibility(domain, jobs):
    field = {"route": "arcs", "schedule": "offers"}[domain]
    tables = [lookup(domain, j) for j in jobs]

    def header(job):
        return {k: v for k, v in job.items() if k != field}

    check(len(set(canonical(job) for job in jobs)) == 6, "duplicate job")
    check(set(header(jobs[0])) == ({"layers", "limit"} if domain == "route"
                                    else {"jobs", "before", "limit"}), "hidden fields")
    check(all(header(j) == header(jobs[0]) and list(t) == list(tables[0])
              for j, t in zip(jobs, tables, strict=True)), "header or order changed")
    p, t = zip(*[(tuple(v[0] for v in q.values()), tuple(v[1] for v in q.values()))
                 for q in tables[2:]], strict=True)
    check(p[0] == p[2] and p[1] == p[3] and sorted(p[0]) == sorted(p[1]), "price leak")
    check(t[0] == t[1] and t[2] == t[3] and sorted(t[0]) == sorted(t[2]), "time leak")
    return tables


def score_shortcuts(table, practice, optimal, old, rival, counts):
    """Give each local price rule both legal plans, even the alternative the solver must find."""
    for i, (a, b) in enumerate(zip(old, rival, strict=True), 1):
        old_fee, rival_fee = table[a][0], table[b][0]
        use_old = old_fee <= rival_fee
        counts[f"leg_{i}_stay_on_tie"] += int(use_old == optimal)
        counts[f"leg_{i}_change_on_tie"] += int((old_fee < rival_fee) == optimal)
        for k, prev in enumerate(practice, 1):
            stay = rival_fee >= prev[b][0]
            counts[f"leg_{i}_relative_practice_{k}"] += int(stay == optimal)


def audit(domain, family):
    practice, tests = family["practice"], family["tests"]
    check(len(practice) == len(tests) == 2 and all(len(row) == 2 for row in tests), "panel size")
    jobs = [*practice, *tests[0], *tests[1]]
    tables = check_visibility(domain, jobs)
    counts = Counter()
    evaluated = [enumerate_job(domain, job, counts) for job in jobs]
    first, second = (e[0] for e in evaluated[:2])
    check(len(first) == 1 and first == second, "practice must identify one repeatable plan")
    old = next(iter(first))
    cost, duration, steps = first[old]
    check(cost == 100, "practice price")
    check(all(table[k] == tables[0][k] for table in tables for k in steps), "changed old plan")
    targets, rivals = [], []
    for table, (eligible, cheapest, violation) in zip(tables[2:], evaluated[2:], strict=True):
        check(len(eligible) == 2 and eligible.get(old) == first[old], "test options")
        check(cheapest < 88, "no cheap timeout")
        check(domain != "schedule" or violation, "no cheap precedence violation")
        other, = eligible.keys() - {old}
        rivals.append(other)
        price, minutes, alt = eligible[other]
        check(price in (88, 112) and minutes != duration, "rival price or time")
        gaps = [table[x][0] - table[y][0] for x, y in zip(steps, alt, strict=True)]
        check(min(gaps) < 0 < max(gaps), "unopposed charges")
        keep = price > cost
        targets.append(keep)
        counts["tests"] += 1
        counts["old_optimal"] += int(keep)
        counts["old_fastest"] += int(duration < minutes)
        counts["fastest_optimal"] += int((duration < minutes) == keep)
        counts["cheapest_without_deadline_fails"] += 1
        counts["cheap_precedence_violations"] += int(violation)
        score_shortcuts(table, tables[:2], keep, steps, alt, counts)
    check(rivals[0] == rivals[1] and rivals[2] == rivals[3] and rivals[0] != rivals[2], "rival identity")
    check(targets[0] == targets[3] != targets[2] == targets[1], "target imbalance")
    check(counts["old_fastest"] == counts["fastest_optimal"] == 2, "speed imbalance")
    return counts


def inspect_domain(domain, n):
    check(type(n) is int and n > 0, "sample size")
    blocked = matrix_holdout.exclusions(domain)
    prior = len(blocked)
    counts, attempts, shapes = Counter(), Counter(), Counter()
    fingerprints = []
    for i in range(1, n + 1):
        family = design.make_family(domain, design.FIXTURE_SEED, i, attempts)
        counts.update(audit(domain, family))
        keys = price_keys(domain, family)
        check(len(keys) == 4 and blocked.isdisjoint(keys), "repeated price signature")
        blocked.update(keys)
        job = interface.project(domain, family["practice"][0])
        shapes[matrix_holdout.key(domain, job, priced=False)] += 1
        fingerprints.append(digest(canonical(family)))
    check(attempts["accepted"] == n and attempts["attempted"] * 2 == sum(attempts.values()),
          "generator accounting")
    return dict(histories=n, attempts=dict(attempts), totals=dict(counts),
                shape_count=len(shapes), max_shape_frequency=max(shapes.values()),
                prior_signatures=prior, new_price_signatures=len(blocked) - prior,
                fixtures_sha256=digest(canonical(fingerprints)))


def report():
    return dict(study="feasibility-v77", purpose="offline-only", model_calls=0,
                domains={domain: inspect_domain(domain, 96) for domain in ("route", "schedule")})


if __name__ == "__main__":
    print(json.dumps(report(), sort_keys=True, indent=2))
