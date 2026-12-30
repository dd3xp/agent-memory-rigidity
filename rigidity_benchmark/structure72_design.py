"""Ten additional cells. Geometry is determined without any model responses."""
from functools import lru_cache
from itertools import combinations, permutations, product
from random import Random

from research.build_reuse import canonical, digest
from . import awm64_design as parent
from . import openness47_design as source
from .schedule_offers import require

STUDY = "structure-v72"
SEED = "d63784af1a62b36d3d777f2b5179cabba167555f53be399f67cf82ac33ef3df2"
MODELS = {"l56": "gpt-5.6-luna", "l6": "gpt-6-luna",
          "g35": "gemini-3.5-flash-lite", "g31": "gemini-3.1-flash-lite"}
CELLS = {m + "-" + task: (model, task) for m, model in MODELS.items()
         for task in ("rollup", "route", "schedule")
         if task != "rollup" or m.startswith("l")}
WIDTHS = (1, 2, 8, 16)
CAP = 1280
ARMS = parent.ARMS


def units(domain, plan):
    if domain == "route":
        return tuple(zip(("S", *plan), (*plan, "T"), strict=True))
    return tuple(zip(range(1, 6), plan, strict=True))


def obeys(plan, before):
    return all(plan.index(a) < plan.index(b) for a, b in before)


def candidates(domain, job):
    if domain == "route":
        return product(*job["layers"])
    return (p for p in permutations(job["jobs"]) if obeys(p, job["before"]))


def feasible(domain, job):
    if domain == "rollup":
        return source.feasible(job)
    prices = {(x, y): fee for x, y, fee in job["arcs" if domain == "route" else "offers"]}
    return {"".join(p): sum(prices[k] for k in units(domain, p))
            for p in candidates(domain, job) if all(k in prices for k in units(domain, p))}


def geometry(domain, rng):
    if domain == "route":
        names = rng.sample("ABCDEFGHIJKL", 12)
        return dict(layers=[names[i:i+3] for i in range(0, 12, 3)])
    jobs = rng.sample("ABCDEFGH", 5)
    before = rng.sample(list(combinations(jobs, 2)), rng.randint(1, 3))
    return dict(jobs=rng.sample(jobs, 5), before=[list(p) for p in before])


def close_to(choices, open_units, size, rng):
    """Remove offers or roads, retaining exactly the requested number of legal plans."""
    rest = choices
    while len(rest) > size:
        counts = {}
        for path in rest.values():
            for k in path:
                counts[k] = counts.get(k, 0) + 1
        drop = [k for k, n in counts.items() if len(rest) - n >= size]
        if not drop:
            return None
        k = rng.choice(drop)
        open_units = open_units - {k}
        rest = {p: path for p, path in rest.items() if k not in path}
    return rest, open_units


def price_offsets(levels, rng):
    """Match the two endpoints and price histogram at each nontrivial width."""
    a, b = levels[2][0].values()
    left, right = [k for k in a if k not in b], [k for k in b if k not in a]
    if len(left) < 3:
        return None
    for _ in range(28):
        delta = {k: -2 for k in rng.sample(left, 3)}
        delta.update({k: 2 for k in rng.sample(right, 3)})
        for w in (8, 16):
            costs = sorted(sum(delta.get(k, 0) for k in path) for path in levels[w][0].values())
            if costs[1] == -6 or costs[-2] == 6 or costs != [-x for x in reversed(costs)]:
                break
        else:
            return delta
    return None


def make_jobs(domain, owner):
    rng = Random(f"{STUDY}/{SEED}/{domain}/{owner}")
    for _ in range(5000):
        spec = geometry(domain, rng)
        paths = {"".join(p): units(domain, p) for p in candidates(domain, spec)}
        if len(paths) < 16:
            continue
        all_units = sorted(set().union(*paths.values()))
        current = paths, set(all_units)
        levels = {}
        for size in (16, 8, 2):
            current = close_to(*current, size, rng)
            if not current:
                break
            levels[size] = current
        if not current:
            continue
        if domain == "schedule" and not any(
                not obeys(p, spec["before"]) and set(units(domain, p)) <= levels[16][1]
                for p in permutations(spec["jobs"])):
            continue
        if rng.randrange(2):
            levels[2] = dict(reversed(list(current[0].items()))), current[1]
        delta = price_offsets(levels, rng)
        if delta:
            break
    else:
        raise ValueError("No balanced family")
    a, b = levels[2][0]
    levels[1] = {a: paths[a]}, levels[2][1] - {rng.choice([k for k in paths[b] if k not in paths[a]])}
    # Vertex potentials telescope along a path. Job offsets sum to zero on every permutation.
    if domain == "route":
        potential = {v: rng.randint(-1, 1) for layer in spec["layers"] for v in layer}
        potential.update(S=0, T=0)
        rank = {v: i + 1 for i, layer in enumerate(spec["layers"]) for v in layer}
        rank["S"] = 0
        base = {(u, v): (6 if rank[u] < 3 else 5) + potential[v] - potential[u] for u, v in all_units}
        field = "arcs"
    else:
        bonus = dict(zip(spec["jobs"], rng.sample([-1, -1, 0, 1, 1], 5), strict=True))
        base = {(i, v): (6 if i <= 3 else 5) + bonus[v] for i, v in all_units}
        field = "offers"
    rng.shuffle(all_units)

    def render(available, sign=1):
        return {**spec, field: [[*k, base[k] + sign * delta.get(k, 0)] for k in all_units if k in available]}

    old = []
    for _ in range(200):
        opened = set(paths[a]) | {k for k in all_units if rng.random() < .42}
        j = render(opened)
        if feasible(domain, j) == {a: 22} and j != render(levels[1][1]) and j not in old:
            old.append(j)
            if len(old) == 2:
                break
    require(len(old) == 2)
    return dict(practice=old, tests={str(w): [render(allowed), render(allowed, -1)]
                                    for w, (_, allowed) in levels.items()}, a=a, b=b)


def job(g, *, old=None, item=None):
    require((old is None) != (item is None))
    if g["domain"] == "rollup":
        return source.task(g, old=old, item=item)
    data = g["family"]
    return data["practice"][old] if item is None else data["tests"][str(item["width"])][int(item["changed"])]


def anchors(g):
    if g["domain"] == "rollup":
        return tuple(source.display(x, g["names"]) for x in (source.A, source.B))
    return g["family"]["a"], g["family"]["b"]


@lru_cache(maxsize=1)
def original():
    return parent.replica()


@lru_cache(maxsize=64)
def family(domain, owner):
    return make_jobs(domain, owner)


def build(cell):
    model, domain = CELLS[cell]
    rng = Random(f"{STUDY}/{SEED}/order/{cell}")
    ids = iter(f"formal-{i:04}" for i in range(1, 1153))
    groups = parent._main(original(), rng, ids.__next__)
    require(len(groups) == 32 and next(ids, None) is None)
    for g in groups:
        if domain != "rollup":
            spec = family(domain, g["owner"])
            for key in set(g) - {"owner", "practice", "writing", "pick", "sequence"}:
                del g[key]
            g["family"] = spec
        g["domain"] = domain
    return dict(study=STUDY, cell=cell, model=model, groups=groups)


def slots(plan):
    out = {}
    for g in plan["groups"]:
        for phase, ids in (("practice", g["practice"]), ("writing", g["writing"].values()),
                           ("test", (r["slot"] for r in g["sequence"]))):
            for slot in ids:
                require(slot not in out)
                out[slot] = dict(model=plan["model"], phase=phase, owner=g["owner"], cell=plan["cell"])
    require(len(out) == 1152)
    return out


def qualify(plan):
    require(plan == build(plan["cell"]))
    slots(plan)
    scenes = []
    for g in plan["groups"]:
        a, b = anchors(g)
        for i in (0, 1):
            require(feasible(g["domain"], job(g, old=i)) == {a: 22})
        require(len(g["sequence"]) == 32)
        require({(r["arm"], r["width"], r["changed"]) for r in g["sequence"]} ==
                set(product(ARMS, WIDTHS, (False, True))))
        last = set()
        for w in WIDTHS:
            jobs = [job(g, item=dict(width=w, changed=x)) for x in (False, True)]
            stable, changed = (feasible(g["domain"], j) for j in jobs)
            require(len(stable) == w and last < set(stable) == set(changed))
            require(stable[a] == 22 and changed[a] == 34)
            if w > 1:
                require(changed[b] == 22 and stable[b] == 34)
                require(sorted(changed.values()) == sorted(stable.values()))
                for costs in (stable, changed):
                    require(sorted(costs.values())[1] > 22 and sorted(costs.values())[-2] < 34)
            require(all(stable[p] + changed[p] == 56 for p in stable))
            scenes.extend(jobs)
            last = set(stable)
    require(len({digest(canonical(j)) for j in scenes}) == 256)
    return digest(canonical(plan))
