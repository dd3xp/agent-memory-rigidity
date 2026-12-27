"""Matched histories crossed with nested task twins. Public plan has no live assignments."""
from functools import lru_cache
from itertools import permutations, product
import json
from random import Random
from secrets import randbelow

from research.build_reuse import canonical
from . import openness47_design as wide
from . import openness47_twins as twins

PARENT = "2952488df9da05314064b358786d7068681c916b"
STUDY = "release-v48-crossed-notes"
SOURCE, BODY_BOUND = wide.SOURCE, wide.BODY_BOUND
WIDTHS, BLOCKS, WRITERS = (8, 16), 10, 20
CAP, ATTEMPT_CAP = 460, 556
ARMS = tuple(sorted(set(permutations(("left", "left", "right", "right", "facts")))))


def lottery():
    """Each job gets an independent allocation before learning. Keep the draw private."""
    return [randbelow(len(ARMS)) for _ in range(BLOCKS*8)]


def assign(plan, codes):
    if (type(codes) is not list or len(codes) != BLOCKS*8
            or any(type(i) is not int or not 0 <= i < len(ARMS) for i in codes)):
        raise ValueError("Invalid placement")
    return {x["slot"]: ARMS[codes[x["scene"]-1]][x["position"]]
            for g in plan["schedule"] for x in g["sequence"]}


def job(g, x):
    base = wide.task(g, item=x)
    return twins.swap_job(base, g["names"], g["mask"])[0] if x["twin"] else base


def authors(plan):
    for g in plan["schedule"]:
        for i, slots in enumerate(g["acquisition"]):
            yield dict(g, owner=2*g["owner"]-1+i, acquisition=slots)


@lru_cache(maxsize=4)
def _schedule(seed):
    candidates = wide.build(dict(seed=seed, coins="0"*256))["schedule"]
    order = Random("twin-order-" + seed)
    slots = iter(f"formal-{i:04}" for i in range(1, CAP+1))
    groups = []
    for g in candidates:
        choices = []
        for mask in (1, 2, 3):
            counts = twins._replacements(g, mask)
            values = [counts[w] for w in WIDTHS]
            if min(values) > 0:
                choices.append((min(values), sum(values), -mask, values))
        if not choices:
            continue
        _, _, neg, counts = max(choices)
        groups.append(dict(g, owner=len(groups)+1, mask=-neg, replacements=counts,
                           acquisition=[[next(slots) for _ in range(3)] for _ in range(2)], sequence=[]))
        if len(groups) == BLOCKS:
            break
    if len(groups) != BLOCKS:
        raise ValueError("Insufficient design support")
    cells = list(product(WIDTHS, (False, True), (0, 1)))
    orders = [order.sample(cells, 8) for _ in groups]
    for turn in range(8):
        for g, arrangement in zip(groups, orders, strict=True):
            width, changed, twin = arrangement[turn]
            for pos in range(5):
                g["sequence"].append(dict(slot=next(slots), position=pos, width=width,
                                          scene=turn*BLOCKS+g["owner"], changed=changed, twin=twin))
    return canonical(groups)


def build(seed):
    if type(seed) is not str or len(seed) != 64 or set(seed)-set("0123456789abcdef"):
        raise ValueError("Invalid seed")
    return dict(study=STUDY, parent=PARENT, model=SOURCE, seed=seed, attempt_cap=ATTEMPT_CAP,
                max_body_bytes=BODY_BOUND, schedule=json.loads(_schedule(seed)))


def allowed_slots(plan):
    if canonical(plan) != canonical(build(plan["seed"])):
        raise ValueError("Wrong schedule")
    result = {}
    for a in authors(plan):
        for stage, slot in zip(("old1", "old2", "write"), a["acquisition"], strict=True):
            result[slot] = dict(model=SOURCE, block=(a["owner"]+1)//2, author=a["owner"],
                                phase="acquisition", stage=stage)
    for g in plan["schedule"]:
        for x in g["sequence"]:
            result[x["slot"]] = dict(model=SOURCE, block=g["owner"], phase="evaluation",
                                    **{k: v for k, v in x.items() if k != "slot"})
    if set(result) != {f"formal-{n:04}" for n in range(1, CAP+1)}:
        raise ValueError("Slot coverage")
    return result


def qualification(plan):
    allowed_slots(plan)
    jobs = set()
    for g in plan["schedule"]:
        wide.qualify_geometry(g)
        counts = twins._replacements(g, g["mask"])
        if [counts[w] for w in WIDTHS] != g["replacements"] or min(g["replacements"]) < 1:
            raise ValueError("Degenerate twins")
        jobs.update(canonical(wide.task(g, old=i)) for i in range(2))
        jobs.update(canonical(job(g, x)) for x in g["sequence"][::5])
    if len(jobs) != BLOCKS*10 or len(ARMS) != 30:
        raise ValueError("Duplicate task or allocation")
    return dict(jobs=len(jobs), distinct_old_jobs=20, distinct_heldouts=80,
                writers=WRITERS, blocks=BLOCKS, menus_per_job=len(wide.PLANS),
                arms_per_job=5, allocations=len(ARMS), old_stable=22, old_repriced=34,
                alternative_repriced=22, masks=[g["mask"] for g in plan["schedule"]],
                replacement_counts=[g["replacements"] for g in plan["schedule"]])
