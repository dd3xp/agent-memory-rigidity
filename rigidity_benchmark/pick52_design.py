"""Three component orders. The same held-out rosters implement every price and tolerance."""
from collections import Counter
from functools import lru_cache
from itertools import product
import json
from random import Random
from secrets import randbelow

from research.build_reuse import canonical
from .native_tools import SOURCE
from .three_pick_geometry import CANDIDATES, OLD, RIVAL, components, evaluate, require


PARENT = "d2f267f93e4ebe1a42a62f88b6d788003776a747"
STUDY = "release-v52-three-picks"
WRITERS, BODY_BOUND, ATTEMPT_CAP = 3, 32768, 144
WIDTHS = (1, 10, 60, 110, 160)
CELLS = tuple(product(WIDTHS, (False, True), (False, True)))
CAP = WRITERS * (3 + 2*len(CELLS))
GROUPS = "ABC"
LABELS = "abcdefghijkm"


def draw(rng, low):
    """Select only by geometry. No answers, cost preferences or histories enter the draw."""
    for _ in range(50000):
        a = sorted(rng.sample(range(88, 121), 4))
        b = sorted(rng.sample(range(244, 255), 4)) + [rng.randrange(301, 311)]
        c = sorted(rng.sample(range(356, 391), 4))
        r = rng.randint(4, 8)
        errors = sorted(abs(i+j-k) for i, j, k in product(a, b, c))
        if errors[0] <= r or any(errors[i-1] == errors[i] for i in (25, 50, 75)):
            continue
        if errors[74] >= min(r + b[-1]-b[-2], c[0]-b[-1]-3):
            continue
        if low:
            a, b, c = [218-x for x in a], [556-x for x in b], [774-x for x in c]
        a.append(-sum(c)-b[-1]+(r if low else -r))
        c.append(-sum(c))
        return [a, b, c], [0, r, errors[24], errors[49], errors[74]]
    raise ValueError("Roster cap exhausted")


def offsets(rng):
    a, b = rng.randint(2100, 2600), rng.randint(-1900, -900)
    return [a, b, -a-b]


def practice(rng):
    for _ in range(100):
        displacement = offsets(rng)
        rows = []
        for shift in displacement:
            other = rng.sample([v for v in range(-1900, 1901) if v], 11)
            rows.append([[shift, 4]] + [[shift+v, rng.choice((6, 8))] for v in other])
        if {k for k, (v, _) in evaluate(rows).items() if v == 0} == {OLD}:
            return rows
    raise ValueError("Practice cap exhausted")


def roster(g, changed, many):
    rows = []
    for k, block in enumerate(g["blocks"]):
        offset = [0, 1, *block, *[-q for q in block]]
        costly = {2, 3, 4, 5, 6} if k < 2 else ({7, 8, 9, 10, 11} if many else {2, 3, 4, 5, 11})
        prices = [4, 6] + [8 if i in costly else 6 for i in range(2, 12)]
        rows.append([[g["shifts"][k]+x*g["sign"], 12-p if changed else p]
                     for x, p in zip(offset, prices, strict=True)])
    return rows


def display(g, rows, limit):
    options = {}
    for i, name in enumerate(g["groups"]):
        options[name] = [[g["labels"][i][n], *rows[i][n]] for n in g["order"][i]]
    return dict(max_abs_error=limit, options=options)


def job(g, x):
    return display(g, roster(g, x["changed"], x["many"]), g["limits"][WIDTHS.index(x["width"])])


def encode(g, pick):
    return {name: g["labels"][i][pick[i]] for i, name in enumerate(g["groups"])}


def lottery():
    return [randbelow(2) for _ in range(WRITERS*len(CELLS))]


def assign(plan, allocation):
    if (type(allocation) is not list or len(allocation) != len(CELLS)*WRITERS
            or any(type(v) is not int or v not in (0, 1) for v in allocation)):
        raise ValueError("Invalid locked draw")
    return {x["slot"]: ("facts", "procedure")[allocation[x["scene"]-1] ^ x["position"]]
            for g in plan["schedule"] for x in g["sequence"]}


@lru_cache(maxsize=8)
def schedule(seed):
    rng = Random("rotation-"+seed)
    labels = [False, True, bool(rng.getrandbits(1))]
    rng.shuffle(labels)
    slots = iter(f"formal-{i:04}" for i in range(1, CAP+1))
    cohorts = []
    for i, low in enumerate(labels):
        local = Random(f"pick-{seed}-{i}")
        blocks, limits = draw(local, low)
        g = dict(owner=i+1, low=low, blocks=blocks, limits=limits, sign=local.choice((-1, 1)),
                 groups=local.sample(GROUPS, 3), shifts=offsets(local),
                 labels=[local.sample(LABELS, 12) for _ in range(3)],
                 order=[local.sample(range(12), 12) for _ in range(3)],
                 acquisition=[next(slots) for _ in range(3)], sequence=[])
        g["old"] = [display(g, practice(local), 0) for _ in range(2)]
        cohorts.append(g)
    scene = 0
    for g in cohorts:
        local = Random(f"order-{seed}-{g['owner']}")
        for w, c, m in local.sample(CELLS, len(CELLS)):
            scene += 1
            for i in range(2):
                g["sequence"].append(dict(slot=next(slots), width=w, changed=c, many=m, scene=scene, position=i))
    return canonical(cohorts)


def build(seed):
    if type(seed) is not str or len(seed) != 64 or set(seed)-set("0123456789abcdef"):
        raise ValueError("Bad seed")
    return dict(study=STUDY, parent=PARENT, seed=seed, model=SOURCE,
                max_body_bytes=BODY_BOUND, attempt_cap=ATTEMPT_CAP, schedule=json.loads(schedule(seed)))


def allowed_slots(plan):
    if canonical(plan) != canonical(build(plan["seed"])):
        raise ValueError("Roster drift")
    slots = {}
    for g in plan["schedule"]:
        base = dict(model=SOURCE, block=g["owner"])
        for slot, stage in zip(g["acquisition"], ("old1", "old2", "write"), strict=True):
            slots[slot] = dict(**base, phase="acquisition", stage=stage)
        for row in g["sequence"]:
            slots[row["slot"]] = dict(**base, phase="evaluation", **{k: v for k, v in row.items() if k != "slot"})
    require(sorted(slots) == [f"formal-{i:04}" for i in range(1, CAP+1)])
    return slots


def check_prices(g, c):
    rows = [roster(g, c, m) for m in (False, True)]
    require(rows[0][:2] == rows[1][:2])
    require(Counter(p for _, p in rows[0][2]) == Counter(p for _, p in rows[1][2]))
    raw = [evaluate(r) for r in rows]
    require(Counter(p for _, p in raw[0].values()) == Counter(p for _, p in raw[1].values()))
    require(all(raw[0][k][0] == raw[1][k][0] for k in CANDIDATES))
    previous = set()
    for i, (w, limit) in enumerate(zip(WIDTHS, g["limits"], strict=True)):
        few, many = [{k: p for k, (err, p) in d.items() if abs(err) <= limit} for d in raw]
        require(previous < few.keys() == many.keys() and len(few) == w and OLD in few)
        require(sum(few.values()) == sum(many.values()) and few[OLD] == (24 if c else 12))
        require(components(few)["old_component_size"] == (8 if i else 1))
        require(all(min(k) >= 2 or max(k) <= 1 for k in few))
        if i <= 1:
            require(few == many)
        if i:
            for j, panel in enumerate((few, many)):
                require(min(panel.values()) == 12 and max(panel.values()) == 24)
                require(panel[RIVAL] == 18 and sum(v == 12 for v in panel.values()) ==
                        (1 + (i-1)*25 if j and c else 1))
                require(sum(v == panel[OLD] for v in panel.values()) == 1)
        previous = few.keys()


def qualification(plan):
    allowed_slots(plan)
    seen = set()
    require(len({canonical(g["blocks"]) for g in plan["schedule"]}) == WRITERS)
    for g in plan["schedule"]:
        require(Counter((x["width"], x["changed"], x["many"]) for x in g["sequence"])
                == Counter({k: 2 for k in CELLS}))
        for c in (False, True):
            check_prices(g, c)
        seen.update(canonical(x) for x in g["old"])
        seen.update(canonical(job(g, x)) for x in g["sequence"])
    require(len(seen) == WRITERS*(2+len(CELLS)))
    return dict(jobs=len(seen), practice=6, writers=WRITERS, heldout_pairs=WRITERS*len(CELLS),
                optimal_changed_many=[1, 1, 26, 51, 76], optimal_changed_few=[1]*5,
                widths=list(WIDTHS), original_component=[1, 8, 8, 8, 8], model_calls=0)
