"""Price cues on paired four-layer routes and precedence-constrained schedules.

The simulator and the instruction format are those of structure72. All generator checks are offline.
"""
from itertools import permutations, product
from random import Random

from research.build_reuse import canonical, digest
from . import structure72_design as base
from .schedule_offers import require

LEVELS = ("early", "late")
FIELDS = {"route": "arcs", "schedule": "offers"}
# Corresponding entries have the same combined price distribution in every tier.
# Two early savings, a tie, and two locally expensive parts of the cheapest plan.
BILLS = (
    ((2, 2, 4, 7, 7), (9, 9, 4, 6, 6)),
    ((1, 3, 4, 6, 8), (9, 9, 4, 5, 7)),
    ((2, 1, 5, 7, 7), (9, 9, 5, 5, 6)),
    ((1, 2, 5, 6, 8), (8, 9, 5, 5, 7)),
    ((2, 1, 4, 8, 7), (9, 9, 4, 6, 6)),
    ((1, 1, 6, 7, 7), (9, 9, 6, 4, 6)),
)


def _paths(domain, spec):
    return {"".join(p): frozenset(base.units(domain, p)) for p in base.candidates(domain, spec)}


def _network(domain, rng):
    for _ in range(2048):
        spec = base.geometry(domain, rng)
        paths = _paths(domain, spec)
        if len(paths) < 2:
            continue
        a, b = rng.sample(list(paths), 2)
        if any(x == y for x, y in zip(a, b, strict=True)):
            continue
        keep = paths[a] | paths[b]
        other = [v for k, v in paths.items() if k not in (a, b)]
        if any(p <= keep for p in other):
            continue
        available = set(keep)
        pool = (set(product(range(1, 6), spec["jobs"])) if domain == "schedule"
                else set().union(*paths.values()))
        possible = sorted(pool - keep)
        rng.shuffle(possible)
        for edge in possible:
            if not any(p <= available | {edge} for p in other):
                available.add(edge)
        inventory = sorted(available)
        rng.shuffle(inventory)
        decoy = {key: rng.randint(1, 3) if domain == "schedule" else rng.randint(1, 9)
                 for key in inventory if key not in keep}
        for key in decoy:
            if ((domain == "route" and key[0] == "S") or
                    (domain == "schedule" and key[0] == 1 and
                     not any(y == key[1] for x, y in spec["before"]))):
                decoy[key] = 9
        if domain == "schedule":
            # Even granting the cheapest price of any valid dispatch (22),
            # dropping the precedence rules must leave a strictly cheaper decoy.
            forbidden = [base.units(domain, p) for p in permutations(spec["jobs"])
                         if not base.obeys(p, spec["before"])]
            if not any(all(e in available for e in p) and
                       sum(decoy.get(e, 9) for e in p) < 22 for p in forbidden):
                continue
        return spec, inventory, decoy, a, b
    raise ValueError("Cannot construct matched network")


def make_family(domain, seed, owner):
    require(domain in FIELDS)
    rng = Random(f"local-prices/{seed}/{domain}/{owner}")
    spec, inventory, decoy, a, b = _network(domain, rng)
    old, new = base.units(domain, a), base.units(domain, b)
    cheap, dear = rng.choice(BILLS)
    first, last = rng.sample([0, 1], 2), rng.sample([3, 4], 2)
    orders = (first + [2] + last, last + [2] + first)

    def render(prices, edges):
        return {**spec, FIELDS[domain]: [[*e, prices[e]] for e in edges]}

    tests = {}
    for tier, order in zip(LEVELS, orders, strict=True):
        tests[tier] = []
        for changed in (False, True):
            prices = dict(decoy)
            for path, rates in zip((old, new), ((dear, cheap) if changed else (cheap, dear)), strict=True):
                prices.update({edge: rates[i] for edge, i in zip(path, order, strict=True)})
            tests[tier].append(render(prices, inventory))
    practice = []
    for drop in rng.sample(new, 2):
        prices = {edge: rng.randint(1, 9) for edge in inventory}
        prices.update(zip(old, rng.sample(rng.choice(BILLS)[0], 5), strict=True))
        edges = [e for e in inventory if e != drop and (e in old or rng.random() < .73)]
        rng.shuffle(edges)
        practice.append(render(prices, edges))
    return dict(a=a, b=b, practice=practice, tests=tests, codes=rng.sample(list("NPQRTUVWX"), 9))

STUDY = "calibration-v74"
SEED = "8c10d8653912750565c188cf18c32d88e7983131330e3636596c2170c4abc0cb"
MODELS = {"g35": base.MODELS["g35"]}
CELLS = {"g35-" + d: (MODELS["g35"], d) for d in FIELDS}
ARMS = ("facts", "procedure")
DISPLAYS = ("direct", "tariff")
CONDITIONS = tuple(product(LEVELS, DISPLAYS, (False, True), ARMS))
N = 32
LOGICAL = N * (3 + len(CONDITIONS))
PHYSICAL = LOGICAL + 64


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


def slots(plan):
    out = {}
    for g in plan["groups"]:
        for phase, names in (("practice", g["practice"]), ("write", g["writing"].values()),
                             ("test", [r["slot"] for r in g["sequence"]])):
            for name in names:
                require(name not in out)
                out[name] = dict(model=plan["model"], cell=plan["cell"], owner=g["owner"], phase=phase)
    require(set(out) == {f"formal-{i:04}" for i in range(1, LOGICAL+1)})
    return out


def qualify(plan):
    require(plan == build(plan["cell"]))
    slots(plan)
    seen = set()
    for g in plan["groups"]:
        domain, fam = g["domain"], g["family"]
        key = FIELDS[domain]
        a, b = fam["a"], fam["b"]
        require(len(set(fam["codes"])) == 9)
        require({(r["width"], r["display"], r["changed"], r["arm"])
                 for r in g["sequence"]} == set(CONDITIONS))
        for j in fam["practice"]:
            require(base.feasible(domain, j) == {a: 22})
            seen.add(digest(canonical(j)))
        ref = fam["tests"]["early"][0][key]
        for tier, jobs in fam["tests"].items():
            for rev, job in enumerate(jobs):
                seen.add(digest(canonical(job)))
                require([row[:2] for row in job[key]] == [row[:2] for row in ref])
                require(sorted(r[2] for r in ref) == sorted(r[2] for r in job[key]))
                cheap, dear = (b, a) if rev else (a, b)
                require(base.feasible(domain, job) == {cheap: 22, dear: 34})
                fees = {(u, v): price for u, v, price in job[key]}
                c, e = (base.units(domain, p) for p in (cheap, dear))
                for i in (0, 1):
                    require(fees[c[i]] != fees[e[i]])
                    require((fees[c[i]] < fees[e[i]]) == (tier == "early"))
                if domain == "schedule":
                    require(min(sum(fees.get(q, 100) for q in base.units(domain, p))
                                for p in permutations(job["jobs"])) < 22)
    require(len(seen) == N*6)
    return digest(canonical(plan))
