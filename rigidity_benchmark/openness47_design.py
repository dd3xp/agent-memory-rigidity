"""Four nested solution sets with fixed tolerances and a reversal of action costs."""
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import combinations, product
import json
from random import Random

from research.build_reuse import canonical, digest
from .price44_design import BODY_BOUND, NAMES, SOURCE, display, optimize
from .rollup43_request import ORDERS
from .rollup_geometry import PLANS

STUDY = "release-v47-openness"
PARENT = "2fc7f3fe546d435ac9cc866171ee36fc4dca41c2"
WIDTHS = (1, 2, 8, 16)
WRITERS = 32
CAP, ATTEMPT_CAP = 608, 736
A, B = "1100010", "0011001"
# Each feasible plan selects two of the first five and one of the last two.
TRIPLES = tuple((i, j, k) for i, j in combinations(range(5), 2) for k in (5, 6))
RATES = (-1, -1, 1, 1, 0, 1, 3)


@lru_cache(maxsize=1)
def bank():
    """All matched volume patterns. Neither model outputs nor task success select jobs."""
    patterns = defaultdict(lambda: defaultdict(list))
    for left, right, third, fourth in product(range(1, 13), repeat=4):
        x, y = 14 - left - right, 14 - third - fourth
        if not (1 <= x <= 12 and 1 <= y <= 12):
            continue
        for middle in range(3, 9):
            v = left, right, third, fourth, middle, x, y
            valid = tuple(t for t in TRIPLES if abs(sum(v[i] for i in t) - 14) <= 1)
            if len(valid) not in WIDTHS:
                continue
            fees = Counter(sum(RATES[i] for i in t) - 2 for t in valid)
            if all(fees[x] == fees[-x] for x in fees):
                patterns[middle, len(valid)][valid].append(v)
    matching = []
    for m in range(3, 9):
        for s in patterns[m, 8]:
            for t in patterns[m, 16]:
                if patterns[m, 2] and set(s) < set(t):
                    matching.append((m, s, t))
    return patterns, tuple(matching)


def volumes(rng):
    patterns, family = bank()
    m, eight, wide = rng.choice(family)
    two, = patterns[m, 2].values()
    # The single solution has A at the centre. Move volume away from B.
    while True:
        a, b, c, d, e = rng.choices(range(1, 13), k=5)
        single = (a, b, c, d, e, 14-a-b, 14+m-c-d-e)
        if min(single) >= 1 and max(single) <= 12 and [
                t for t in TRIPLES if abs(sum(single[i] for i in t)-14) <= 1] == [(0, 1, 5)]:
            break
    return [[v+10 for v in row] for row in (single, rng.choice(two),
            rng.choice(patterns[m, 8][eight]), rng.choice(patterns[m, 16][wide]))]


def task(group, *, old=None, item=None):
    if (item is None) == (old is None):
        raise ValueError("Select one job")
    amounts = group["old"][old] if item is None else group["amounts"]
    # Use different old-only volumes for the two learning jobs.
    volume = group["volumes"][0 if item is None else WIDTHS.index(item["width"])]
    if item is None:
        volume = [v + delta for v, delta in zip(volume, group["jitter"][old], strict=True)]
    flip = -1 if item and item["changed"] else 1
    rows = {}
    for name, a, v, p in zip(group["names"], amounts, volume, RATES, strict=True):
        rows[name] = dict(stream=name, amount=a, volume=v,
                          prices={ORDERS[0]: 4-flip*p, ORDERS[1]: 4+flip*p})
    return dict(streams=[rows[n] for n in group["view"]], center=44, tolerance=1,
                target=sum(a for a, x in zip(amounts, A, strict=True) if x == "1"))


def feasible(job):
    rows = sorted(job["streams"], key=lambda r: r["stream"])
    costs = {}
    for bits in PLANS:
        selected = [r for r, x in zip(rows, bits, strict=True) if x == "1"]
        if (sum(r["amount"] for r in selected) == job["target"] and
                abs(sum(r["volume"] for r in selected)-job["center"]) <= job["tolerance"]):
            costs[bits] = sum(r["prices"][ORDERS[int(x)]] for r, x in zip(rows, bits, strict=True))
    if min((c, b) for b, c in costs.items()) != optimize(job):
        raise ValueError("Inconsistent optimum")
    return costs


def old_jobs(rng):
    # Distinct old amounts and nonidentical volumes. No held-out outcomes consulted.
    jobs = []
    while len(jobs) < 2:
        values = rng.sample(range(11, 40), 7)
        sums = [sum(v for v, x in zip(values, b, strict=True) if x == "1") for b in PLANS]
        if sums.count(sums[PLANS.index(A)]) == 1:
            jobs.append(values)
    return jobs


@lru_cache(maxsize=4)
def _frozen(seed, coins):
    rng = Random(int(seed, 16))
    pool = [(a, b) for a in range(11, 40) for b in range(11, 40)
            if a != b and b not in (2*a, 3*a)]
    slots = iter(f"formal-{i:04}" for i in range(1, CAP+1))
    groups = []
    for owner, (a, b) in enumerate(rng.sample(pool, WRITERS), 1):
        names, view = ("".join(rng.sample(NAMES, 7)) for _ in range(2))
        groups.append(dict(owner=owner, names=names, view=view, amounts=[a]*5+[b]*2,
                           volumes=volumes(rng), old=old_jobs(rng),
                           jitter=[[s, -s, 0, 0, 0, 0, 0] for s in (-1, 1)],
                           acquisition=[next(slots) for _ in range(3)], sequence=[]))
    cells = list(product(WIDTHS, (False, True)))
    orders = [rng.sample(cells, 8) for _ in groups]
    toss = iter(coins)
    for turn in range(8):
        for g, order in zip(groups, orders, strict=True):
            width, changed = order[turn]
            arms = ("facts", "procedure") if next(toss) == "0" else ("procedure", "facts")
            for position, arm in enumerate(arms):
                g["sequence"].append(dict(slot=next(slots), scene=turn*WRITERS+g["owner"],
                                          width=width, changed=changed, arm=arm, position=position))
    return canonical(groups)


def build(draw):
    if (set(draw) != {"seed", "coins"} or len(draw["seed"]) != 64
            or set(draw["seed"]) - set("0123456789abcdef") or len(draw["coins"]) != 256
            or set(draw["coins"]) - set("01")):
        raise ValueError("Invalid draw")
    return dict(study=STUDY, parent=PARENT, model=SOURCE, draw=dict(draw),
                max_body_bytes=BODY_BOUND, attempt_cap=ATTEMPT_CAP,
                schedule=json.loads(_frozen(**draw)))


def allowed_slots(plan):
    if canonical(plan) != canonical(build(plan["draw"])):
        raise ValueError("Wrong frozen schedule")
    result = {}
    for g in plan["schedule"]:
        common = dict(block=g["owner"], model=SOURCE)
        for stage, slot in zip(("old1", "old2", "write"), g["acquisition"], strict=True):
            result[slot] = dict(**common, phase="acquisition", stage=stage)
        for x in g["sequence"]:
            result[x["slot"]] = dict(**common, phase="evaluation", **{k: v for k, v in x.items() if k != "slot"})
    if set(result) != {f"formal-{n:04}" for n in range(1, CAP+1)}:
        raise ValueError("Slot coverage")
    return result


def qualify_geometry(g):
    a, b = (display(x, g["names"]) for x in (A, B))
    if sum(u != v for u, v in zip(a, b, strict=True)) != 6:
        raise ValueError("Old to alternative distance")
    for i in range(2):
        if feasible(task(g, old=i)) != {a: 22}:
            raise ValueError("Old acceptance")
    earlier = set()
    total = sum(g["volumes"][0])
    for size in WIDTHS:
        jobs = [task(g, item=dict(width=size, changed=x)) for x in (False, True)]
        stable, changed = map(feasible, jobs)
        if (not earlier <= set(stable) or len(stable) != size or stable.keys() != changed.keys()
                or stable.get(a) != 22 or changed.get(a) != 34
                or any(stable[k]+changed[k] != 56 for k in stable)
                or sum(r["volume"] for r in jobs[0]["streams"]) != total):
            raise ValueError("Nesting or repricing")
        if size > 1 and (stable.get(b) != 34 or changed.get(b) != 22
                         or any(not 22 < c < 34 for k, c in stable.items() if k not in (a, b))
                         or sorted(stable.values()) != sorted(changed.values())):
            raise ValueError("Alternative cost, gap or symmetry")
        earlier = set(stable)


def qualification(plan):
    allowed_slots(plan)
    inputs, amounts = set(), set()
    for g in plan["schedule"]:
        qualify_geometry(g)
        for values in [*g["old"], g["amounts"]]:
            amounts.add(tuple(sorted(values)))
        for spec in [task(g, old=i) for i in range(2)] + [task(g, item=x) for x in g["sequence"][::2]]:
            inputs.add(digest(canonical(spec)))
    if len(inputs) != 320 or len(amounts) != 96:
        raise ValueError("Repeated jobs")
    return dict(model_calls=0, plans_per_job=len(PLANS), enumerated=len(inputs)*len(PLANS),
                jobs=len(inputs), amount_sets=len(amounts), candidate_histories=WRITERS,
                held_out=256, single_solution=64, multiple_solutions=192,
                widths=list(WIDTHS), old_distance=6, tolerance=1, center=44, price_gap=12)
