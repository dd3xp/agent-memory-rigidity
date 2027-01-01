"""Independent enumeration and recovery of the base behind a v78 panel."""
from collections import Counter
from copy import deepcopy
from itertools import permutations, product

from research import check_feasibility77 as baseline
from research.build_reuse import canonical
from research.check_feasibility77 import check

FIELDS = {"route": "arcs", "schedule": "offers"}


def _plans(domain, job, table):
    """Yield all fully quoted submissions, including precedence violations."""
    if domain == "route":
        for path in product(*job["layers"]):
            steps = tuple(zip(("S", *path), (*path, "T"), strict=True))
            if all(k in table for k in steps):
                yield steps, True
    else:
        for order in permutations(job["jobs"]):
            steps = tuple(enumerate(order, 1))
            if all(k in table for k in steps):
                valid = all(order.index(a) < order.index(b) for a, b in job["before"])
                yield steps, valid


def _totals(table, steps):
    return tuple(sum(table[k][i] for k in steps) for i in (0, 1))


def unchanged_rows(domain, practice):
    """Try recovering the unique old plan using equality of visible rows alone."""
    first, second = (baseline.lookup(domain, job) for job in practice)
    candidates = [path for path, legal in _plans(domain, practice[0], first) if legal]
    old, = [path for path in candidates if _totals(first, path)[1] <= practice[0]["limit"]]
    result = {}
    for rule, columns in (("price", (0,)), ("minutes", (1,)), ("both", (0, 1))):
        matches = [path for path in candidates
                   if all(first[k][i] == second[k][i] for k in path for i in columns)]
        result[rule] = int(matches == [old])
    return result


def _recover(domain, practice, original_table, old, counts):
    """Infer offsets from the old order in a test, independently of the generator."""
    field = FIELDS[domain]
    restored = deepcopy(practice)
    after = []
    for job in restored:
        observed = baseline.lookup(domain, job)
        change = [tuple(observed[k][i] - original_table[k][i] for i in (0, 1)) for k in old]
        check(all(p and m for p, m in change), "unchanged old item")
        check(tuple(map(sum, zip(*change, strict=True))) == (0, 0), "unbalanced shifts")
        # The target layer (route) or the time slot (schedule) identifies a position.
        if domain == "route":
            stage = {node: i for i, layer in enumerate(job["layers"]) for node in layer}
            stage["T"] = 4
        for row in job[field]:
            i = stage[row[1]] if domain == "route" else row[0] - 1
            row[2] -= change[i][0]
            row[3] -= change[i][1]
        corrected = baseline.lookup(domain, job)
        for path, legal in _plans(domain, job, observed):
            check(_totals(corrected, path) == _totals(observed, path), "changed complete plan")
            counts["complete_practice_plans"] += 1
            counts["precedence_violations"] += int(not legal)
        after.append(observed)
    check(all(after[0][k][i] != after[1][k][i] for k in old for i in (0, 1)),
          "matching practice rows")
    return restored


def audit(domain, family, original=None):
    """Validate the transformed panel. With a source, also verify exact inversion."""
    check(set(family) == {"practice", "tests"}, "unknown family fields")
    practice, tests = family["practice"], family["tests"]
    check(len(practice) == len(tests) == 2 and all(len(row) == 2 for row in tests), "panel size")
    jobs = [*practice, *tests[0], *tests[1]]
    tables = baseline.check_visibility(domain, jobs)
    counts = Counter()
    answers = [baseline.enumerate_job(domain, job, counts)[0] for job in jobs]
    check(len(answers[0]) == 1 and answers[0] == answers[1], "practice mismatch")
    old, = answers[0]
    cost, _, steps = answers[0][old]
    check(cost == 100 and all(a.get(old) == answers[0][old] for a in answers[2:]), "old plan")
    restored = dict(practice=_recover(domain, practice, tables[2], steps, counts), tests=tests)
    if original is not None:
        check(canonical(original["tests"]) == canonical(tests), "changed test")
        check(canonical(original) == canonical(restored), "practice not a uniform shift")
    reference = baseline.audit(domain, restored)
    check(reference["submissions"] == counts["submissions"], "submission count")
    for prefix, panel in (("base", restored), ("shifted", family)):
        for key, value in unchanged_rows(domain, panel["practice"]).items():
            counts[f"{prefix}_{key}"] = value
            check(prefix == "base" or not value, "old plan identifiable by equality")
    counts.update({k: reference[k] for k in ("tests", "old_optimal", "fastest_optimal",
                                              "cheapest_without_deadline_fails",
                                              "cheap_precedence_violations")})
    return restored, counts
