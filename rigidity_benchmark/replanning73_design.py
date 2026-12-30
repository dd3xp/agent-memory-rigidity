"""Paired interventions on the information needed to reconsider a learned plan."""
from copy import deepcopy
from functools import lru_cache
from itertools import product
from random import Random

from research.build_reuse import canonical, digest
from . import openness47_design as rollup
from . import structure72_design as tasks
from .schedule_offers import require

STUDY = "replanning-v73"
SEED = "4956b3aa23a64f82d4a5c89e2cbc9865285a9caab35044d2ab2232abbbc5a126"
N = 64
ARMS = ("facts", "procedure", "instruction", "record")
AIDS = ("none", "feasible", "priced")
CONDITIONS = tuple(product((False, True), AIDS, ARMS))
MODELS = {key: tasks.MODELS[key] for key in ("g35", "l56")}
DOMAINS = ("rollup", "route")
CELLS = {f"{k}-{domain}": (model, domain) for k, model in MODELS.items() for domain in DOMAINS}
LOGICAL = N * (3 + len(CONDITIONS))
PHYSICAL = LOGICAL + 128


@lru_cache(maxsize=2)
def sheets(domain):
    """Only the generator is inherited. No historical job or response enters the draw."""
    require(domain in DOMAINS)
    if domain == "route":
        return [dict(family=tasks.make_jobs(domain, f"{STUDY}/{SEED}/{i}")) for i in range(1, N + 1)]
    groups = []
    for half in (0, 1):
        seed = digest(canonical([STUDY, SEED, domain, half]))
        for sheet in rollup.build(dict(seed=seed, coins="0" * 256))["schedule"]:
            groups.append({k: v for k, v in sheet.items() if k not in ("owner", "acquisition", "sequence")})
    return groups


def build(cell):
    model, domain = CELLS[cell]
    rng = Random(f"{STUDY}/{SEED}/order/{cell}")
    first = [0, 1] * (N // 2)
    Random(f"{STUDY}/{SEED}/display/{domain}").shuffle(first)
    groups = []
    for i, source in enumerate(sheets(domain), 1):
        g = dict(deepcopy(source), owner=i, domain=domain, pick=0, first=first[i-1])
        g["practice"] = [f"formal-{3*i-2:04}", f"formal-{3*i-1:04}"]
        g["writing"] = {"procedure": f"formal-{3*i:04}"}
        g["sequence"] = []
        for j, (changed, aid, arm) in enumerate(rng.sample(CONDITIONS, len(CONDITIONS))):
            g["sequence"].append(dict(slot=f"formal-{(3+j)*N+i:04}", width=2,
                                      changed=changed, aid=aid, arm=arm))
        groups.append(g)
    return dict(study=STUDY, cell=cell, model=model, groups=groups)


def slots(plan):
    out = {}
    for g in plan["groups"]:
        groups = (("practice", g["practice"]), ("write", g["writing"].values()),
                  ("test", [r["slot"] for r in g["sequence"]]))
        for phase, names in groups:
            for name in names:
                require(name not in out)
                out[name] = dict(model=plan["model"], cell=plan["cell"], owner=g["owner"], phase=phase)
    require(set(out) == {f"formal-{i:04}" for i in range(1, LOGICAL + 1)})
    return out


def qualify(plan):
    require(plan == build(plan["cell"]) and len(plan["groups"]) == N)
    slots(plan)
    seen = set()
    for g in plan["groups"]:
        a, b = tasks.anchors(g)
        require(a != b and len(g["sequence"]) == len(CONDITIONS))
        require({(r["changed"], r["aid"], r["arm"]) for r in g["sequence"]} == set(CONDITIONS))
        for i in range(2):
            old = tasks.job(g, old=i)
            require(tasks.feasible(g["domain"], old) == {a: 22})
            spec = tasks.job(g, item=dict(width=2, changed=bool(i)))
            require(tasks.feasible(g["domain"], spec) == {a: 34 if i else 22, b: 22 if i else 34})
            seen.update((digest(canonical(old)), digest(canonical(spec))))
    require(len(seen) == 4 * N and sum(g["first"] for g in plan["groups"]) == N // 2)
    return digest(canonical(plan))
