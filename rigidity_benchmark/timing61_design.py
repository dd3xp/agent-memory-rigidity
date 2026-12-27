"""A common action graph with two refund levels and two starting states."""

from random import Random
from secrets import randbelow
from string import ascii_uppercase

from research.build_reuse import canonical
from .inspection_timing import ADVANCE, CHECK, FEE, Graph, PRICES, ROOT, STAGE, State
from .native_tools import SOURCE
from .schedule_offers import require


STUDY = "release-v61-inspection-timing"
PARENT = "0a6ba0e9c29e4f7d74831b2f461353863ec21206"
WRITERS = 8
CELLS = (("free", 4), ("free", 10), ("assigned", 4), ("assigned", 10))
PAIRS = WRITERS * len(CELLS)
CAP, ATTEMPT_CAP, BODY_BOUND = 216, 232, 32768
ARMS = ("facts", "procedure")


def build(seed):
    require(len(seed) == 64 and set(seed) <= set("0123456789abcdef"))
    rng = Random(int(seed, 16))
    slots = iter(f"formal-{i:04}" for i in range(1, CAP+1))

    def order(start, lost, **kwargs):
        count = 2 if start == "assigned" else 3
        visits = [next(slots) for _ in range(count)]
        return dict(start=start, lost=lost, slot=visits[0], visits=visits, **kwargs)

    schedule = []
    for owner in range(1, WRITERS+1):
        names = rng.sample(ascii_uppercase, 8)
        practice = [order("free", loss, training_rate=price)
                    for loss, price in zip(rng.sample([4, 10], 2), (46, 42), strict=True)]
        group = dict(owner=owner, names=names, reverse=bool(rng.randrange(2)), practice=practice,
                     write=next(slots), sequence=[])
        for i, cell in enumerate(rng.sample(CELLS, len(CELLS)), 1):
            scene = (owner-1)*len(CELLS) + i
            for position in (0, 1):
                group["sequence"].append(order(*cell, scene=scene, position=position))
        schedule.append(group)
    require(next(slots, None) is None)
    require(len(set(tuple(g["names"]) for g in schedule)) == WRITERS)
    return dict(study=STUDY, seed=seed, parent=PARENT, model=SOURCE, schedule=schedule,
                attempt_cap=ATTEMPT_CAP, max_body_bytes=BODY_BOUND)


def allowed_slots(plan):
    require(canonical(plan) == canonical(build(plan["seed"])))
    slots = {}
    for g in plan["schedule"]:
        base = dict(model=SOURCE, block=g["owner"])
        slots[g["write"]] = dict(**base, phase="acquisition", stage="write")
        for r in g["practice"] + g["sequence"]:
            phase = "evaluation" if "scene" in r else "acquisition"
            for i, slot in enumerate(r["visits"], 4-len(r["visits"])):
                slots[slot] = dict(**base, phase=phase, stage=f"decision-{i}")
    require(sorted(slots) == [f"formal-{i:04}" for i in range(1, CAP+1)])
    return slots


def lottery():
    return [randbelow(2) for _ in range(PAIRS)]


def assign(plan, allocation):
    require(type(allocation) is list and len(allocation) == PAIRS
            and all(type(i) is int and i in (0, 1) for i in allocation))
    return {r["slot"]: ARMS[allocation[r["scene"]-1] ^ r["position"]]
            for g in plan["schedule"] for r in g["sequence"]}


def prices(r):
    a, b = PRICES
    return a, (b[0], r.get("training_rate", b[1]), *b[2:])


def initial(r):
    return (STAGE[0],) if r["start"] == "assigned" else ()


def qualification(plan):
    slots = allowed_slots(plan)
    for g in plan["schedule"]:
        require(all(min(card) == 34 and card.count(34) == 1
                    for r in g["practice"] for card in prices(r)))
        for r in g["sequence"]:
            require(prices(r) == PRICES)
            graph = Graph(r["lost"])
            start = State(initial(r))
            opt = {a for a in start.actions() if graph.cost_to_go(start, a) == graph.value(start)}
            require(opt == ({CHECK} if start == ROOT or r["lost"] == 4 else {"waive"}))
    return dict(study=STUDY, histories=WRITERS, acquisition_jobs=WRITERS*2, heldout_pairs=PAIRS,
                legal_plans=8, copies=2, deposit=ADVANCE, inspection_fee=FEE, possible_calls=len(slots),
                free_optimum=60, assigned_optimum_including_prepayment=[64, 68], model_calls=0)
