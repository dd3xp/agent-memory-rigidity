"""Registered allocation of selective reuse decisions on held-out file pairs."""
from dataclasses import asdict
from functools import lru_cache
from random import Random

from research.build_reuse import canonical, digest
from .crossed_history_control import layout_seed
from .diversity_design import aliases
from .incumbent_design import old_slots
from .native_tools import SOURCE
from .selective_graph import METHODS
from .selective_reuse_control import CHANGED, World, design
from .split_learning import Lesson
from .split_release import PAIRS

STUDY = "release-v29-selective-reuse"
PARENT = "e2657be1fec8aad9f1370d67664a63d7c3e51bb1"
SEED = 29419703
CAP, ATTEMPT_CAP, BODY_BOUND = 216, 232, 32768
ARMS = ("facts", "note")
# Independent 32-bit random draws made once before acquisition. Index writer*4+width-1.
COINS = dict(arm=1170318657, mirror=3383224281, control=4248169907)


def order(kind, writer, width):
    return -1 if (COINS[kind] >> (4*writer+width-1)) & 1 else 1


@lru_cache(maxsize=1)
def menus():
    ranks = list(range(4))*2
    Random(SEED+17).shuffle(ranks)
    return tuple((layout_seed(SEED+5000*(i+1), set(), rank), rank) for i, rank in enumerate(ranks))


@lru_cache(maxsize=1)
def lessons():
    result = []
    for i, (menu, _) in enumerate(menus()):
        available = [f"w{k}" for k in range(8) if f"w{k}" not in aliases(menu, 4).values()]
        seeds = []
        for j in range(2):
            start = SEED + 50000 + 500*(2*i+j)
            seeds.append(next(s for s in range(start, start+450)
                              if aliases(s+37, 1)[METHODS[0]] == available[(i+j) % 4]))
        result.append(Lesson(i+1, tuple(seeds), PAIRS[i % 4]))
    return tuple(result)


def world_of(owner, item):
    world = World(owner-1, item["width"], item["target"], item["free"])
    if world.kind != item["kind"] or world.rotation != item["rotation"] or world.source != item["source"]:
        raise ValueError("Wrong world or writer")
    return world


def plan():
    roster = [dict(lesson=asdict(h), slots=old_slots(h.owner)) for h in lessons()]
    permutation = Random(SEED+1)
    groups, n = [], 24
    for i, (seed, rank) in enumerate(menus()):
        units = []
        for width in range(1, 5):
            worlds = [w for w in design() if (w.writer, w.width) == (i, width)]
            a, b, control = worlds
            if (a.kind, b.kind) != CHANGED:
                raise ValueError("Missing mirrors")
            units.extend([([a, b][::order("mirror", i, width)], "arm"), ([control], "control")])
        permutation.shuffle(units)
        sequence = []
        for window, (worlds, draw) in enumerate(units, 1):
            for world in worlds:
                for arm in ARMS[::order(draw, i, world.width)]:
                    n += 1
                    sequence.append(dict(slot=f"formal-{n:04}", arm=arm, window=window,
                                         kind=world.kind, target=world.target, free=world.free,
                                         source=world.source, width=world.width, rotation=world.rotation))
        groups.append(dict(name=f"h{i+1}", owner=i+1, sources=[i+1], anchor_rank=rank,
                           heldout=SEED+i, menu_seed=seed, sequence=sequence))
    if n != CAP:
        raise ValueError("Changed allocation")
    return dict(study=STUDY, seed=SEED, model=SOURCE, cap=CAP, parent=PARENT, coins=dict(COINS),
                prefix="old_order_new_files_cold_checked", actions_left=16, attempt_cap=ATTEMPT_CAP,
                max_body_bytes=BODY_BOUND, workspaces=4, acquisition=roster, schedule=groups,
                roster_sha256=digest(canonical([roster, groups])))


def check_plan(value):
    if canonical(value) != canonical(plan()):
        raise ValueError("Unexpected learning sources, targets, slot order or assignments")
    return digest(canonical(value))


def allowed_slots(value):
    check_plan(value)
    allowed = {s: dict(model=SOURCE, phase="acquisition", block=p["lesson"]["owner"])
               for p in value["acquisition"] for s in p["slots"].values()}
    for group in value["schedule"]:
        for item in group["sequence"]:
            tags = {k: v for k, v in item.items() if k != "slot"}
            allowed[item["slot"]] = dict(model=SOURCE, phase="evaluation", block=group["owner"],
                                         folder=group["name"], **tags)
    if set(allowed) != {f"formal-{n:04}" for n in range(1, CAP+1)}:
        raise ValueError("Unregistered slot")
    return allowed


def bounded_sender(send):
    """Bound all physical sends, including byte-identical retries. One fresh worker."""
    from threading import Lock
    import json
    lock = Lock()
    remaining = ATTEMPT_CAP

    def guarded(url, body, key, kind):
        nonlocal remaining
        if (kind != "google" or len(body) > BODY_BOUND
                or json.loads(body)["generationConfig"]["maxOutputTokens"] != 8192):
            raise ValueError("Unregistered provider or budget")
        with lock:
            if not remaining:
                raise RuntimeError("Physical attempt cap reached")
            remaining -= 1
        return send(url, body, key, kind)

    return guarded
