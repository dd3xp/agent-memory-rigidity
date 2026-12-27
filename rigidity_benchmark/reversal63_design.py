"""Matched practice tariffs. Published display blocks and private pre-exposure lottery."""

from random import Random
from secrets import randbelow
from string import ascii_uppercase

from research.build_reuse import canonical
from .native_tools import SOURCE
from .practice_fees import LABELS, PRACTICE, TEST, Tariff, summary
from .schedule_offers import require


STUDY = "release-v63-practice-reversal"
PARENT = "f603247e54dfe1617eac6031e91e35f0e56b1ad5"
BLOCKS = 8
WRITERS, PAIRS = 2*BLOCKS, 4*BLOCKS
CAP, ATTEMPT_CAP, BODY_BOUND = 208, 224, 32768
ARMS = ("facts", "procedure")


def build(seed):
    require(len(seed) == 64 and set(seed) <= set("0123456789abcdef"))
    rng = Random(int(seed, 16))
    slots = iter(f"formal-{i:04}" for i in range(1, CAP+1))

    def job(**fields):
        visits = [next(slots), next(slots)]
        return dict(slot=visits[0], visits=visits, **fields)

    # Cross fee/display order and ticket color, two blocks per combination.
    order = rng.sample([(x, y) for x in (False, True) for y in (False, True)]*2, BLOCKS)
    groups = []
    for block, rank in enumerate(rng.sample(range(8), BLOCKS)):
        letters = sorted(rng.sample(ascii_uppercase, 8))
        focus = [letters[rank], letters[7-rank]]
        names = focus + rng.sample([k for k in letters if k not in focus], 6)
        for pos in (0, 1):
            groups.append(dict(block=block, position=pos, owner=2*block+pos+1, names=names,
                               reverse=order[block][0], flip=order[block][1],
                               practice=[job(rate=v) for v in (46, 42)], write=next(slots),
                               sequence=[job(rate=22, scene=i, index=j)
                                         for i in (0, 1) for j in (0, 1)]))
    require(next(slots, None) is None)
    return dict(study=STUDY, parent=PARENT, seed=seed, model=SOURCE, schedule=groups,
                attempt_cap=ATTEMPT_CAP, max_body_bytes=BODY_BOUND)


def allowed_slots(plan):
    require(canonical(plan) == canonical(build(plan["seed"])))
    slots = {}
    for g in plan["schedule"]:
        meta = dict(model=SOURCE, block=g["owner"])
        slots[g["write"]] = dict(**meta, phase="acquisition", stage="write")
        for r in g["practice"] + g["sequence"]:
            phase = "evaluation" if "scene" in r else "acquisition"
            for i, slot in enumerate(r["visits"], 1):
                slots[slot] = dict(**meta, phase=phase, stage=f"decision-{i}")
    require(sorted(slots) == [f"formal-{i:04}" for i in range(1, CAP+1)])
    return slots


def lottery():
    # Matched order in each block. Four independent private coins per block.
    return [[randbelow(2) for _ in range(4)] for _ in range(BLOCKS)]


def assign(plan, allocation):
    allowed_slots(plan)
    require(type(allocation) is list and len(allocation) == BLOCKS)
    groups = []
    for g in plan["schedule"]:
        bits = allocation[g["block"]]
        require(type(bits) is list and len(bits) == 4
                and all(type(i) is int and i in (0, 1) for i in bits))
        label = LABELS[bits[0] ^ g["position"]]
        seq = [dict(**r, price=("low", "high")[bits[1] ^ r["scene"]],
                    arm=ARMS[bits[2+r["scene"]] ^ r["index"]]) for r in g["sequence"]]
        groups.append({**g, "label": label, "sequence": seq})
    return groups


def tariff(g, r):
    fees = TEST[r["price"]] if "price" in r else PRACTICE[g["label"]]
    return Tariff(r["rate"], *fees)


def qualification(plan):
    slots = allowed_slots(plan)
    groups = plan["schedule"][::2]
    for idx in range(2):
        require(sorted(sorted(g["names"]).index(g["names"][idx]) for g in groups) == list(range(8)))
    require(len({tuple(g["names"]) for g in groups}) == BLOCKS)
    for rev in (False, True):
        for flip in (False, True):
            require(sum(g["reverse"] == rev and g["flip"] == flip for g in groups) == 2)
    for bit in range(16):
        sample = assign(plan, [[(bit >> i) & 1 for i in range(4)] for _ in range(BLOCKS)])
        for a, b in zip(sample[::2], sample[1::2], strict=True):
            require(a["label"] != b["label"] and all(a[k] == b[k] for k in ("block", "reverse", "flip", "names")))
            require({(r["arm"], r["price"]) for r in a["sequence"]} ==
                    {(arm, key) for arm in ARMS for key in TEST})
            for r, t in zip(a["sequence"], b["sequence"], strict=True):
                require((r["price"], r["arm"], tariff(a, r)) == (t["price"], t["arm"], tariff(b, t)))
    space = summary()
    return dict(study=STUDY, model_calls=0, blocks=BLOCKS, histories=WRITERS, possible_calls=len(slots),
                acquisition_jobs=2*WRITERS, heldout_pairs=PAIRS, lottery_configurations_per_block=16,
                practice=space["practice"], heldout=space["test"])
