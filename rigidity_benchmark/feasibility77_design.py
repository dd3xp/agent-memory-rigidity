"""Offline generation of paired dispatch tasks. Does not draw or run a model study."""
from collections import Counter
from itertools import permutations
from random import Random

from . import structure72_design as rules

FIELDS = {"route": "arcs", "schedule": "offers"}
FIXTURE_SEED = "feasibility-v77-offline-only"
STATIC_COUNT = 8


def _structure(domain, rng):
    spec = rules.geometry(domain, rng)
    paths = {"".join(p): rules.units(domain, p) for p in rules.candidates(domain, spec)}
    if len(paths) < STATIC_COUNT:
        return None
    pool = sorted(set().union(*paths.values()))
    narrowed = rules.close_to(paths, set(pool), STATIC_COUNT, rng)
    if not narrowed:
        return None
    active, available = narrowed
    inventory = sorted(available)
    rng.shuffle(inventory)
    forbidden = []
    if domain == "schedule":
        # Dropping precedence must leave an apparently feasible, cheaper option.
        for p in permutations(spec["jobs"]):
            if rules.obeys(p, spec["before"]):
                continue
            parts = rules.units(domain, p)
            if set(parts) <= available:
                forbidden.append(parts)
        if not forbidden:
            return None
    return spec, inventory, active, forbidden


def _total(table, steps):
    return sum(table[k] for k in steps)


def _rank(duration, paths):
    return sorted((_total(duration, steps), name) for name, steps in paths.items())


def _clocks(inventory, paths, rng):
    """Hold A fixed. Independently permute the remaining durations until the other plan flips."""
    first = {k: rng.randint(3, 17) for k in inventory}
    (ta, a), (tb, b), (third, _) = _rank(first, paths)[:3]
    if ta + 2 > tb or tb == third:
        return None
    old = set(paths[a])
    pool = [k for k in inventory if k not in old]
    durations = [first[k] for k in pool]
    for _ in range(36):
        rng.shuffle(durations)
        second = first | dict(zip(pool, durations, strict=True))
        (tc, c), (_, runner_up), (next_time, _) = _rank(second, paths)[:3]
        if runner_up != a or c == b or tc >= ta:
            continue
        upper = min(third, next_time)
        if tb >= upper:
            continue
        ub = [k for k in paths[b] if k not in old and k not in paths[c]]
        uc = [k for k in paths[c] if k not in old and k not in paths[b]]
        if min(len(ub), len(uc)) < 3:
            continue
        return (first, second), rng.randrange(tb, upper), (a, b, c), (ub, uc)
    return None


def _crossed_prices(fees, old, alternative):
    """Both plans must win on at least one of their five individual charges."""
    gaps = [fees[x] - fees[y] for x, y in zip(old, alternative, strict=True)]
    return min(gaps) < 0 < max(gaps)


def _prices(paths, inventory, forbidden, clocks, limit, names, private, rng):
    """Swap two pairs of quotes on exclusive steps while preserving the full fee histogram."""
    a, b, c = names
    ub, uc = private
    # Every submitted plan has five charges. Solve three totals before exchanging quotes.
    for _ in range(100):
        base = {k: rng.randint(6, 34) for k in inventory}
        left, right = rng.sample(ub, 3), rng.sample(uc, 3)
        first = rng.randint(2, 10)
        second = 12 - first
        base[left[0]] = base[right[0]] = rng.randint(5 + first, 35 - first)
        base[left[1]] = base[right[1]] = rng.randint(5 + second, 35 - second)
        for name, leg in [(a, rng.choice(paths[a])), (b, left[2]), (c, right[2])]:
            base[leg] += 100 - _total(base, paths[name])
        if not all(5 <= n <= 35 for n in base.values()):
            continue
        tables = [base | {left[0]: base[left[0]] + first * d, right[0]: base[right[0]] - first * d,
                          left[1]: base[left[1]] + second * d, right[1]: base[right[1]] - second * d}
                  for d in (-1, 1)]
        if any(min(_total(fees, steps) for steps in paths.values()) >= 88 for fees in tables):
            continue
        if not all(_crossed_prices(fees, paths[a], paths[rival])
                   for fees in tables for rival in (b, c)):
            continue
        if forbidden and not all(
            any(_total(clock, s) <= limit and _total(fees, s) < 88 for s in forbidden)
            for fees in tables for clock in clocks
        ):
            continue
        return tables
    return None


def _render(domain, spec, inventory, clock, fees, limit):
    return {**spec, "limit": limit, FIELDS[domain]: [[*k, fees[k], clock[k]] for k in inventory]}


def make_family(domain, seed, owner, log=None):
    """The four tests share a single history. Neither panel axis is a label for the optimum."""
    if domain not in FIELDS or not isinstance(seed, str) or not seed or type(owner) is not int or owner < 1:
        raise ValueError("Invalid fixture parameters")
    rng = Random(f"feasibility-v77/{domain}/{seed}/{owner}")
    if log is None:
        log = Counter()
    for _ in range(2500):
        log["attempted"] += 1
        draft = _structure(domain, rng)
        if draft is None:
            log["structure"] += 1
            continue
        spec, inventory, paths, forbidden = draft
        pair = _clocks(inventory, paths, rng)
        if pair is None:
            log["clocks"] += 1
            continue
        clocks, limit, names, private = pair
        tables = _prices(paths, inventory, forbidden, clocks, limit, names, private, rng)
        if not tables:
            log["prices"] += 1
            continue
        rng.shuffle(tables)
        old = set(paths[names[0]])
        practice = []
        for _ in range(80):
            clock = {k: clocks[0][k] if k in old else rng.randint(3, 17) for k in inventory}
            if any(_total(clock, steps) <= limit for n, steps in paths.items() if n != names[0]):
                continue
            fees = {k: tables[0][k] if k in old else rng.randint(5, 35) for k in inventory}
            # Ignoring the deadline must fail even during practice.
            if min(_total(fees, steps) for steps in paths.values()) >= 100:
                continue
            practice.append(_render(domain, spec, inventory, clock, fees, limit))
            if len(practice) == 2:
                break
        if len(practice) != 2:
            log["practice"] += 1
            continue
        jobs = [[_render(domain, spec, inventory, t, f, limit) for f in tables] for t in clocks]
        log["accepted"] += 1
        return dict(practice=practice, tests=jobs)
    raise ValueError("Feasibility search exhausted")
