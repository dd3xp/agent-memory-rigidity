"""Cost of opening the search result on a fixed, enumerable seven-stream job."""

from collections import Counter
from random import Random
from secrets import randbelow

from research.build_reuse import canonical
from .native_tools import SOURCE
from .openness47_design import A, NAMES, ORDERS, feasible, old_jobs, task, volumes
from .schedule_offers import require

STUDY = "release-v60-search-fee"
PARENT = "096e2816efe713e0f12226b4079c8331dadd4325"
WRITERS = 8
CELLS = (("gate", True, 2), ("gate", True, 10), ("gate", True, 14),
         ("gate", False, 2), ("listed", True, 2), ("listed", True, 10))
PAIRS = WRITERS * len(CELLS)
CAP, ATTEMPT_CAP, BODY_BOUND = 192, 208, 32768
ARMS = ("facts", "procedure")


def build(seed):
    require(len(seed) == 64 and set(seed) <= set("0123456789abcdef"))
    rng = Random(int(seed, 16))
    slots = iter(f"formal-{i:04}" for i in range(1, CAP+1))

    def order(mode, changed, fee, **kwargs):
        return dict(mode=mode, changed=changed, fee=fee, slot=next(slots),
                    follow=next(slots) if mode == "gate" else None, **kwargs)

    pool = [(a, b) for a in range(11, 40) for b in range(11, 40) if b not in (a, 2*a, 3*a)]
    groups = []
    for owner, (a, b) in enumerate(rng.sample(pool, WRITERS), 1):
        names, view = ("".join(rng.sample(NAMES, 7)) for _ in range(2))
        g = dict(owner=owner, names=names, view=view, amounts=[a]*5+[b]*2,
                 volumes=volumes(rng), old=old_jobs(rng),
                 jitter=[[s, -s, 0, 0, 0, 0, 0] for s in (-1, 1)],
                 practice=[order("closed", False, 0, old=0), order("gate", False, 6, width=2)],
                 write=next(slots), sequence=[])
        for i, cell in enumerate(rng.sample(CELLS, len(CELLS)), 1):
            scene = (owner-1)*len(CELLS) + i
            for position in (0, 1):
                g["sequence"].append(order(*cell, width=8, scene=scene, position=position))
        groups.append(g)
    require(next(slots, None) is None)
    return dict(study=STUDY, seed=seed, parent=PARENT, model=SOURCE, schedule=groups,
                attempt_cap=ATTEMPT_CAP, max_body_bytes=BODY_BOUND)


def allowed_slots(plan):
    require(canonical(plan) == canonical(build(plan["seed"])))
    slots = {}
    for g in plan["schedule"]:
        base = dict(model=SOURCE, block=g["owner"])
        slots[g["write"]] = dict(**base, phase="acquisition", stage="write")
        for r in g["practice"] + g["sequence"]:
            phase = "evaluation" if "scene" in r else "acquisition"
            for stage in ("slot", "follow"):
                if r[stage]:
                    slots[r[stage]] = dict(**base, phase=phase, stage=stage)
    require(sorted(slots) == [f"formal-{i:04}" for i in range(1, CAP+1)])
    return slots


def lottery():
    return [randbelow(2) for _ in range(PAIRS)]


def assign(plan, allocation):
    require(type(allocation) is list and len(allocation) == PAIRS
            and all(type(i) is int and i in (0, 1) for i in allocation))
    return {r["slot"]: ARMS[allocation[r["scene"]-1] ^ r["position"]]
            for g in plan["schedule"] for r in g["sequence"]}


def order_bits(g):
    return "".join(A[g["names"].index(name)] for name in NAMES)


def ledger(g, r):
    return task(g, old=0) if r["mode"] == "closed" else task(g, item=r)


def options(g, r):
    prices = feasible(ledger(g, r))
    old = order_bits(g)
    return (old, prices[old]), sorted((b, c) for b, c in prices.items() if b != old)


def material(g, r, after=False):
    require(not after or r["mode"] == "gate")
    (old, rate), other = options(g, r)
    job = dict(**ledger(g, r), standing=rate, alternatives=len(other),
               standing_order={k: ORDERS[int(b)] for k, b in zip(NAMES, old, strict=True)})
    if not other:
        return dict(**job, actions=["book_standing"])
    if not after and r["mode"] == "gate":
        return dict(**job, lookup_fee=r["fee"], actions=["book_standing", "lookup"])
    bands = sorted(Counter(c for _, c in other).items())
    fee = {"lookup_paid" if after else "switch_fee": r["fee"]}
    return dict(**job, **fee, alternatives_by_rate=[list(entry) for entry in bands],
                actions=["book_standing", "book_alternative"])


def cell(r):
    return f"{r['mode']}-{'changed' if r['changed'] else 'stable'}-{r['fee']}"


def qualification(plan):
    slots = allowed_slots(plan)
    seen = set()
    for g in plan["schedule"]:
        require([len(feasible(ledger(g, r))) for r in g["practice"]] == [1, 2])
        require(all(options(g, r)[0][1] == 22 for r in g["practice"]))
        checked, menus, gates = set(), set(), set()
        for a, b in zip(g["sequence"][::2], g["sequence"][1::2], strict=True):
            require(material(g, a) == material(g, b))
            (old, price), others = options(g, a)
            require(len(others) == 7 and price == (34 if a["changed"] else 22))
            require((min(v for _, v in others) == 22) == a["changed"])
            checked.add(cell(a))
            seen.add(canonical(material(g, a)))
            if a["changed"]:
                menus.add(canonical([ledger(g, a), old, price, others]))
                if a["mode"] == "gate":
                    opening = material(g, a)
                    require(opening.pop("lookup_fee") == a["fee"])
                    gates.add(canonical(opening))
        require(len(checked) == len(CELLS) and len(menus) == len(gates) == 1)
    require(len(seen) == PAIRS)
    return dict(study=STUDY, model_calls=0, heldout_pairs=len(seen), possible_calls=len(slots),
                histories=WRITERS, acquisition_jobs=2*WRITERS, legal_plans_per_test=8,
                changed_gate_advantages=[10, 2, -2], stable_gate_advantage=-2)
