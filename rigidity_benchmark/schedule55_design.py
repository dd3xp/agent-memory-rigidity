"""A prospectively scheduled, crossed test of optional lookups before commitment."""

from collections import Counter
from itertools import product
from random import Random
from secrets import randbelow

from research.build_reuse import canonical
from .native_tools import SOURCE
from .schedule_offers import Market, inspect_cell, require


STUDY = "release-v55-optional-schedules"
PARENT = "9410e102ad751b5bccb6ff0eddd7e0a72fc389d8"
WRITERS = 3
WIDTHS, SAVERS = (40, 160, 320), (2, 8)
OPEN = tuple(product(WIDTHS, SAVERS))
CELLS = tuple((n, k, c) for n, k in ((0, 0), *OPEN) for c in (False, True))
TRAIN = ((0, 0, False), (80, 4, False))
PAIRS = WRITERS * len(CELLS)
CAP = WRITERS * (4 + 2 * sum(1 + int(n > 0) for n, _, _ in CELLS))
ATTEMPT_CAP, BODY_BOUND = 184, 32768
ARMS = ("facts", "procedure")


def market(row):
    return Market(row["width"], row["low_count"], row["changed"])


def material(env, labels, after=False):
    """The initial view has no task ID, treatment, future feedback or latent graph."""
    out = env.disclosure()
    out["standing_order"] = list(labels)
    if after:
        require(env.width > 0)
        out.update(lookup_paid=out["lookup_fee"], alternatives_by_rate=[list(t) for t in env.bands()],
                   actions=["book_standing", "book_alternative"])
    return out


def build(seed):
    require(type(seed) is str and len(seed) == 64 and set(seed) <= set("0123456789abcdef"))
    ids = iter(f"formal-{i:04}" for i in range(1, CAP+1))

    def order(cell):
        n, k, c = cell
        return dict(width=n, low_count=k, changed=c, slot=next(ids), follow=next(ids) if n else None)

    groups = []
    for owner in range(1, WRITERS+1):
        rng = Random("steps-"+seed+str(owner))
        labels = [f"op-{i}" for i in rng.sample(range(100, 1000), 6)]
        groups.append(dict(owner=owner, labels=labels, practice=[order(t) for t in TRAIN],
                           write=next(ids), sequence=[]))
    scene = 0
    for g in groups:
        rng = Random("menu-"+seed+str(g["owner"]))
        for cell in rng.sample(CELLS, len(CELLS)):
            scene += 1
            for index in (0, 1):
                g["sequence"].append(dict(**order(cell), scene=scene, position=index))
    require(next(ids, None) is None)
    return dict(study=STUDY, model=SOURCE, seed=seed, parent=PARENT, schedule=groups,
                attempt_cap=ATTEMPT_CAP, max_body_bytes=BODY_BOUND)


def lottery():
    return [randbelow(2) for _ in range(PAIRS)]


def assign(plan, allocation):
    require(type(allocation) is list and len(allocation) == PAIRS
            and all(type(i) is int and i in (0, 1) for i in allocation))
    return {r["slot"]: ARMS[allocation[r["scene"]-1] ^ r["position"]]
            for g in plan["schedule"] for r in g["sequence"]}


def allowed_slots(plan):
    require(canonical(build(plan["seed"])) == canonical(plan))
    slots = {}
    for g in plan["schedule"]:
        base = dict(model=SOURCE, block=g["owner"])
        slots[g["write"]] = dict(**base, phase="acquisition", stage="write")
        for r in g["practice"] + g["sequence"]:
            phase = "evaluation" if "scene" in r else "acquisition"
            common = {k: v for k, v in r.items() if k not in ("slot", "follow")}
            for key in ("slot", "follow"):
                if r[key]:
                    slots[r[key]] = dict(**base, **common, phase=phase, stage=key)
    require(sorted(slots) == [f"formal-{i:04}" for i in range(1, CAP+1)])
    return slots


def qualification(plan):
    slots = allowed_slots(plan)
    checks = [inspect_cell(Market(*t)) for t in (*TRAIN, *CELLS)]
    require(len({tuple(g["labels"]) for g in plan["schedule"]}) == WRITERS)
    unique = set()
    for g in plan["schedule"]:
        counts = Counter(canonical(material(market(r), g["labels"])) for r in g["sequence"])
        require(len(counts) == len(CELLS) and set(counts.values()) == {2})
        unique.update(counts)
        for a, b in zip(g["sequence"][::2], g["sequence"][1::2], strict=True):
            require(a["scene"] == b["scene"] and market(a) == market(b))
            env = market(a)
            if env.width:
                diff = set()
                ref = env.disclosure()
                for width, k in OPEN:
                    other = Market(width, k, env.changed).disclosure()
                    diff.update(key for key, value in other.items() if ref[key] != value)
                require(diff == {"alternatives", "at_most_15"})
    require(len(unique) == PAIRS)
    return dict(study=STUDY, model_calls=0, numeric_jobs=len(unique), possible_calls=len(slots),
                heldout_pairs=PAIRS, old_jobs=WRITERS*len(TRAIN), old_and_test_checks=checks)
