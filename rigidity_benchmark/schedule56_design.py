"""Prospective tariff study. Optional inspection and assigned booking use distinct starts."""

from collections import Counter
from fractions import Fraction
from itertools import product
from random import Random
from secrets import randbelow

from research.build_reuse import canonical
from .native_tools import SOURCE
from .schedule_offers import LOOKUP, Market, require
from .schedule_tariff_uncertainty import Tariff


STUDY = "release-v56-tariff-review"
PARENT = "609e31852afea4e08b4d61f1faff84605803fce0"
WRITERS = 3
WIDTHS, SAVERS = (40, 320), (2, 8)
OPEN = tuple(product(WIDTHS, SAVERS))
# The final entry counts sale tickets out of four for optional inspection only.
TRAIN = (("closed", 0, 0, False, 0), ("optional", 160, 8, False, 3))
EARLY = tuple(("optional", n, k, True, p) for p in (1, 3) for n, k in OPEN)
LATE = tuple(("sale", n, k, True, 0) for n, k in OPEN)
CONTROLS = (("optional", 40, 2, False, 3), ("sale", 40, 2, False, 0),
            ("sale", 320, 8, False, 0), ("regular", 40, 2, True, 0),
            ("regular", 320, 2, True, 0))
CELLS = EARLY + LATE + CONTROLS
PAIRS = WRITERS * len(CELLS)
CAP = WRITERS * (4 + 2 * sum(1 + int(t[0] == "optional") for t in CELLS))
ATTEMPT_CAP, BODY_BOUND = 184, 32768
ARMS = ("facts", "procedure")


def key(r):
    return tuple(r[name] for name in ("start", "width", "low_count", "changed", "tickets"))


def market(row):
    """The random outcome is part of the private execution state, not the opening view."""
    return (*key(row), row["sale"])


def tariff(env):
    start, n, k, changed, tickets, sale = env
    require(env[:5] in CELLS + TRAIN and start != "closed" and type(sale) is bool)
    require(start == "optional" or (start == "sale") == sale)
    # For assigned states the first action has already happened. No prior is provided or scored.
    return Tariff(Market(n, k, changed), Fraction(tickets or 2, 4))


def material(env, labels, after=False):
    start, n, _, _, _, sale = env
    visible = dict(standing_order=list(labels))
    if start == "closed":
        require(not after and env == (*TRAIN[0], False))
        return dict(**visible, standing=12, alternatives=0, actions=["book_standing"])
    contract = tariff(env)
    if start == "optional":
        visible.update(contract.opening())
        if not after:
            return dict(**visible, actions=["book_standing", "lookup"])
    else:
        require(not after)
        visible.update(standing=contract.market.old, alternatives=n)
    bands = sorted(Counter(contract.rates(sale)).items())
    return dict(**visible, lookup_paid=LOOKUP,
                opened_by="agent" if after else "service",
                alternatives_by_rate=[list(v) for v in bands],
                actions=["book_standing", "book_alternative"])


def build(seed):
    require(type(seed) is str and len(seed) == 64 and set(seed) <= set("0123456789abcdef"))
    ids = iter(f"formal-{i:04}" for i in range(1, CAP+1))

    def order(cell, sale):
        start, n, k, c, tickets = cell
        return dict(width=n, low_count=k, changed=c, start=start, tickets=tickets, sale=sale,
                    slot=next(ids), follow=next(ids) if start == "optional" else None)

    groups = []
    for owner in range(1, WRITERS+1):
        labels = [f"op-{i}" for i in Random("steps-"+seed+str(owner)).sample(range(100, 1000), 6)]
        draw = Random("practice-"+seed+str(owner)).randrange(4)
        practice = [order(TRAIN[0], False), order(TRAIN[1], draw < 3)]
        groups.append(dict(owner=owner, labels=labels, practice=practice, write=next(ids), sequence=[]))
    scene = 0
    for g in groups:
        rng = Random("menu-"+seed+str(g["owner"]))
        for cell in rng.sample(CELLS, len(CELLS)):
            scene += 1
            sale = rng.randrange(4) < cell[-1] if cell[0] == "optional" else cell[0] == "sale"
            for position in (0, 1):
                g["sequence"].append(dict(**order(cell, sale), scene=scene, position=position))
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
    require(len({tuple(g["labels"]) for g in plan["schedule"]}) == WRITERS)
    views = set()
    for g in plan["schedule"]:
        labels = g["labels"]
        seen = set()
        for a, b in zip(g["sequence"][::2], g["sequence"][1::2], strict=True):
            require(a["scene"] == b["scene"] and market(a) == market(b))
            env = market(a)
            t = tariff(env)
            seen.add(key(a))
            view = material(env, labels)
            views.add(canonical(view))
            if a["start"] == "optional":
                require(view == material((*key(a), not a["sale"]), labels))
                require(t.market.old - t.expected_lookup() == (a["tickets"]-2 if a["changed"] else -2))
                view = material(env, labels, True)
            else:
                require("sale_probability" not in view and "sale_low_count" not in view)
            bands = view["alternatives_by_rate"]
            require(sum(count for rate, count in bands) == a["width"])
            require(sum(c for rate, c in bands if rate < view["standing"]) ==
                    (a["low_count"] if a["sale"] and a["changed"] else 0))
        require(seen == set(CELLS) and not seen.intersection(TRAIN))
    require(len(views) == PAIRS)
    return dict(study=STUDY, model_calls=0, numeric_jobs=len(views), possible_calls=len(slots),
                heldout_pairs=PAIRS, old_jobs=WRITERS*len(TRAIN),
                voluntary_pairs=WRITERS*(len(EARLY)+1), assigned_pairs=WRITERS*(len(LATE)+4))
