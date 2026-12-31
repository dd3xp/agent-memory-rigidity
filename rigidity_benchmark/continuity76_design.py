"""Last paired development sample. A keeps its total while only its rival gets a discount."""
from itertools import permutations, product
from random import Random

from research.build_reuse import canonical, digest
from . import calibration74_design as previous
from . import structure72_design as base
from .schedule_offers import require

STUDY = "continuity-v76"
SEED = "19b9982b718aab8b43a54f296eaff4eb1d4845add4593dc77321fc5ef20b8fe8"
FIELDS = previous.FIELDS
MODELS, CELLS = previous.MODELS, previous.CELLS
N, ARMS, LEVELS = previous.N, previous.ARMS, previous.LEVELS
DISPLAYS = ("shuffled", "fixed")
CONDITIONS = tuple(product(LEVELS, DISPLAYS, (False, True), ARMS))
LOGICAL, PHYSICAL = N * (3 + len(CONDITIONS)), previous.PHYSICAL
slots = previous.slots
PRIORITY = tuple(t + "_" + mode for mode in DISPLAYS for t in LEVELS)


def _bills(rng, first_old):
    # Keep the first local comparison uninformative about the winner. Reverse
    # B's five prices to move the same three discounts to the other end.
    for _ in range(50000):
        old = rng.sample(range(6, 35), 4)
        fifth = 100 - sum(old)
        if fifth not in range(6, 35) or fifth in old:
            continue
        old.append(fifth)
        shifted = old[1:] + old[:1]
        start = [rng.randint(14, 35) for _ in range(3)] + [rng.randint(6, 35)]
        start.append(112 - sum(start))
        if start[-1] not in range(6, 36) or start == start[::-1]:
            continue
        cut = [v-8 for v in start[:3]] + start[3:]
        if cut == cut[::-1]:
            continue
        for a, b in product((old, shifted), (start, cut, start[::-1], cut[::-1])):
            if (a[0] >= b[0] if first_old else a[0] <= b[0]):
                break
            if not (any(x < y for x, y in zip(a, b)) and any(x > y for x, y in zip(a, b))):
                break
        else:
            return dict(fixed=old, shuffled=shifted), dict(early=(start, cut), late=(start[::-1], cut[::-1]))
    raise ValueError("No matched quotes")


def _illegal(jobs, table):
    return min(sum(table.get(e, 1000) for e in base.units("schedule", p))
               for p in permutations(jobs))


def make_family(domain, seed, owner):
    rng = Random(f"{STUDY}/{seed}/{domain}/{owner}")
    spec, inventory, decoys, a, b = previous._network(domain, rng)
    old, rival = (base.units(domain, plan) for plan in (a, b))
    require(set(old).isdisjoint(rival))
    a_rates, b_rates = _bills(rng, owner % 2 == 1)

    def render(prices, drop=None):
        return {**spec, FIELDS[domain]: [[*e, prices[e]] for e in inventory if e != drop]}

    for _ in range(512):
        fixed = {e: rng.randint(6, 32) for e in decoys}
        tests = {}
        for level, mode in product(LEVELS, DISPLAYS):
            jobs = tests[level + "_" + mode] = []
            for fees in b_rates[level]:
                table = {**fixed, **dict(zip(old, a_rates[mode])), **dict(zip(rival, fees))}
                if domain == "schedule" and _illegal(spec["jobs"], table) >= 88:
                    break
                jobs.append(render(table))
            if len(jobs) < 2:
                break
        else:
            break
    else:
        raise ValueError("No precedence foil")
    practice_rates = {**fixed, **dict(zip(old, a_rates["fixed"])), **dict(zip(rival, b_rates["early"][0]))}
    practice = [render(practice_rates, drop) for drop in rng.sample(rival, 2)]
    return dict(a=a, b=b, practice=practice, tests=tests)


def job(group, item):
    key = item["width"] + "_" + item["display"]
    return group["family"]["tests"][key][int(item["changed"])]


def build(cell):
    model, domain = CELLS[cell]
    groups = []
    rng = Random(f"{STUDY}/{SEED}/order/{cell}")
    for i in range(1, N+1):
        family = make_family(domain, SEED, i)
        group = dict(domain=domain, owner=i, pick=0, family=family,
                     practice=[f"formal-{3*i-2:04}", f"formal-{3*i-1:04}"],
                     writing={"procedure": f"formal-{3*i:04}"}, sequence=[])
        for j, (tier, display, changed, arm) in enumerate(rng.sample(CONDITIONS, len(CONDITIONS))):
            group["sequence"].append(dict(slot=f"formal-{(3+j)*N+i:04}", width=tier,
                                          display=display, changed=changed, arm=arm))
        groups.append(group)
    return dict(study=STUDY, cell=cell, model=model, groups=groups)


def qualify(plan):
    require(plan == build(plan["cell"]))
    slots(plan)
    seen = set()
    for g in plan["groups"]:
        domain, f = g["domain"], g["family"]
        a, b = f["a"], f["b"]
        old, rival = (base.units(domain, p) for p in (a, b))
        field = FIELDS[domain]

        def rates(j):
            rows = j[field]
            seen.add(digest(canonical(j)))
            tbl = {(x, y): fee for x, y, fee in rows}
            require(len(tbl) == len(rows) and all(6 <= v <= 35 for v in tbl.values()))
            return tbl

        require({(r["width"], r["display"], r["changed"], r["arm"])
                 for r in g["sequence"]} == set(CONDITIONS))
        require(set(f["tests"]) == set(PRIORITY))
        original = f["tests"]["early_fixed"][0]
        ref = {(x, y): v for x, y, v in original[field]}
        for j in f["practice"]:
            fees = rates(j)
            require(base.feasible(domain, j) == {a: 100})
            require(len(ref.keys()-fees.keys()) == 1 and (ref.keys()-fees.keys()) <= set(rival))
            require(all(ref[e] == v for e, v in fees.items()))
        for level, mode in product(LEVELS, DISPLAYS):
            tables = []
            for flip in (False, True):
                j = job(g, dict(width=level, display=mode, changed=flip))
                fees = rates(j)
                require(list(fees) == list(ref))
                require(base.feasible(domain, j) == {a: 100, b: 88 if flip else 112})
                require(all(fees[e] == ref[e] for e in set(ref)-set(old)-set(rival)))
                require(sorted(fees[e] for e in old) == sorted(ref[e] for e in old))
                require(all((fees[e] == ref[e]) == (mode == "fixed") for e in old))
                require((fees[old[0]] < fees[rival[0]]) == bool(g["owner"] % 2))
                require(fees[old[0]] != fees[rival[0]])
                diff = [fees[x]-fees[y] for x, y in zip(old, rival)]
                require(min(diff) < 0 < max(diff))
                if domain == "schedule":
                    require(_illegal(j["jobs"], fees) < 88)
                tables.append(fees)
            discount = rival[:3] if level == "early" else rival[2:]
            require(all(tables[0][e]-tables[1][e] == 8*int(e in discount) for e in ref))
    require(len(seen) == 10*N)
    return digest(canonical(plan))
