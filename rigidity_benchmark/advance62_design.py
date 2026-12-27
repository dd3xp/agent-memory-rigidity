"""Fixed assigned decisions. Only the original low-loss cell is the replication."""

from random import Random
from secrets import randbelow
from string import ascii_uppercase

from research.build_reuse import canonical
from . import assigned_advance as graph
from .inspection_timing import ADVANCE, FEE
from .schedule_offers import require
from .timing61_design import ARMS, ATTEMPT_CAP, BODY_BOUND, CAP, SOURCE, WRITERS, prices

STUDY = "release-v62-matched-advance"
PARENT = "e58efe6fc77adb4627d15686671b0e2edb1fb26b"
CELLS = {"A4": ("original", 0, 4), "B4": ("equal", 0, 4), "C4": ("equal", 7, 4),
         "B10": ("equal", 0, 10), "C10": ("equal", 7, 10)}
PAIRS = WRITERS * len(CELLS)


def build(seed):
    require(len(seed) == 64 and set(seed) <= set("0123456789abcdef"))
    rng = Random(int(seed, 16))
    slots = iter(f"formal-{i:04}" for i in range(1, CAP+1))

    def job(start, lost, **fields):
        visits = [next(slots) for _ in range(3 if start == "free" else 2)]
        return dict(start=start, lost=lost, slot=visits[0], visits=visits, **fields)

    ranks = rng.sample(range(8), WRITERS)
    flips = rng.sample([False, True]*4, WRITERS)
    schedule = []
    for owner, rank in enumerate(ranks, 1):
        # Each target occupies every displayed rank once, independent of the color flip.
        alphabet = sorted(rng.sample(ascii_uppercase, 8))
        old, alt = alphabet[rank], alphabet[7-rank]
        others = [v for v in alphabet if v not in (old, alt)]
        names = [old, *rng.sample(others, 6), alt]
        practice = [job("free", lost, training_rate=price)
                    for lost, price in zip(rng.sample([4, 10], 2), (46, 42), strict=True)]
        group = dict(owner=owner, names=names, reverse=flips[owner-1], practice=practice,
                     write=next(slots), sequence=[])
        for i, key in enumerate(rng.sample(list(CELLS), len(CELLS)), 1):
            mode, paid, loss = CELLS[key]
            scene = (owner-1)*len(CELLS) + i
            for position in (0, 1):
                group["sequence"].append(job("assigned", loss, menu=mode, paid=paid, cell=key,
                                             scene=scene, position=position))
        schedule.append(group)
    require(next(slots, None) is None)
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


def qualification(plan):
    slots = allowed_slots(plan)
    groups = plan["schedule"]
    require(sum(g["reverse"] for g in groups) == WRITERS//2)
    for target in (0, 7):
        ranks = [sorted(g["names"]).index(g["names"][target]) for g in groups]
        require(sorted(ranks) == list(range(8)))
    for g in groups:
        require(all(min(card) == 34 and card.count(34) == 1
                    for r in g["practice"] for card in prices(r)))
        require(sorted(r["cell"] for r in g["sequence"][::2]) == sorted(CELLS))
    for loss in graph.LOSSES:
        require(graph.audit("equal", loss)["equivalent"])
    minima = {}
    for key, (mode, paid, loss) in CELLS.items():
        act = graph.continuation(graph.menu(mode), loss, paid)
        row = {a: r["best"] for a, r in act.items()}
        require(row == {"inspect": 60+loss, "waive": 68})
        minima[key] = row
    return dict(study=STUDY, histories=WRITERS, acquisition_jobs=2*WRITERS, heldout_pairs=PAIRS,
                legal_plans=8, copies=2, deposit=ADVANCE, inspection_fee=FEE, possible_calls=len(slots),
                floors=minima, matched_paths_per_loss=72, model_calls=0)
