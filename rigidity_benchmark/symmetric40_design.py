"""Frozen assignment for an incumbent wrong on both streams and two symmetric stale targets."""
from dataclasses import asdict
from functools import lru_cache
from itertools import product
from random import Random

from research.build_reuse import canonical, digest
from .crossed_history_control import layout_seed
from .diversity_design import aliases
from .incumbent_design import old_slots
from .mirror_correction import CHECKLIST, past_names
from .native_tools import SOURCE
from .selective_graph import METHODS
from .split_learning import Lesson
from .split_release import PAIRS
from .symmetric_repair import World

STUDY = "release-v40-symmetric-repair"
PARENT = "c5588f0ef81f58c4930eee8660f71c81a138bc7d"
SEED = 40515342
ORDER_SEED = 176064156181327
CONTROL_POSITIONS = ((0, 1), (3, 1), (1, 2), (2, 1), (2, 1), (2, 3), (3, 1), (2, 1), (3, 1), (1, 3), (1, 3), (2, 3), (3, 1), (3, 1), (2, 1), (0, 2), (3, 1), (0, 1), (0, 2), (1, 0), (1, 3), (3, 1), (3, 2), (2, 0), (2, 3), (0, 2), (1, 3), (2, 1), (1, 3), (0, 1), (1, 0), (1, 3))
SWAP = 673990185
CAP, ATTEMPT_CAP, BODY_BOUND = 152, 168, 32768
ARMS = ("off", "matched", "A", "B")


@lru_cache(maxsize=1)
def lessons():
    roster = []
    for quartet, goal in product(range(2), range(4)):
        names = past_names(SEED, quartet)
        seeds = []
        for j, name in enumerate(names):
            start = SEED + 1000 + 500 * (2 * len(roster) + j)
            seeds.append(next(k for k in range(start, start + 450)
                              if aliases(k + 37, 1)[METHODS[0]] == name))
        roster.append(Lesson(len(roster) + 1, tuple(seeds), PAIRS[goal]))
    return tuple(roster)


@lru_cache(maxsize=4)
def settings(panel):
    avoid = set(past_names(SEED, panel // 2))
    layout = layout_seed(SEED + 10000 + panel * 5000, avoid, panel)
    return SEED + panel, layout


@lru_cache(maxsize=1)
def scenes():
    return tuple(World(2*q + (t.bit_count() % 2), width, t)
                 for q, t, width in product(range(2), range(4), range(1, 5)))


def arms(idx):
    first, second = CONTROL_POSITIONS[idx]
    pair = iter(("B", "A") if SWAP >> idx & 1 else ("A", "B"))
    return ["off" if j == first else "matched" if j == second else next(pair) for j in range(4)]


def author(world, arm):
    target = world.writers[ARMS.index(arm)]
    return None if target is None else 4 * (world.panel // 2) + target + 1


def world_of(owner, item):
    scene = scenes()[item["scene"]]
    if (scene.panel // 2 + 1 != owner or scene.panel != item["anchor_rank"]
            or scene.width != item["width"] or scene.rotation != item["rotation"]
            or scene.target != item["target"] or scene.incumbent != item["incumbent"]
            or settings(scene.panel) != (item["heldout"], item["menu_seed"])
            or author(scene, item["arm"]) != item["writer"]):
        raise ValueError("Wrong panel, target, failed product or workflow")
    return scene


def plan():
    roster = [dict(lesson=asdict(h), slots=old_slots(h.owner)) for h in lessons()]
    n, schedule = 24, []
    rng = Random(ORDER_SEED)
    for q in range(2):
        windows = [(i, s) for i, s in enumerate(scenes()) if s.panel // 2 == q]
        rng.shuffle(windows)
        sequence = []
        for window, (idx, s) in enumerate(windows, 1):
            heldout, layout = settings(s.panel)
            for position, arm in enumerate(arms(idx), 1):
                n += 1
                sequence.append(dict(slot=f"formal-{n:04}", scene=idx, window=window, position=position,
                                     width=s.width, rotation=s.rotation, target=s.target,
                                     arm=arm, incumbent=s.incumbent, writer=author(s, arm),
                                     heldout=heldout, menu_seed=layout, anchor_rank=s.panel))
        schedule.append(dict(owner=q+1, name=f"quartet{q+1}",
                             sources=list(range(4*q+1, 4*q+5)), sequence=sequence))
    if n != CAP:
        raise ValueError("Unbalanced assignment")
    return dict(study=STUDY, seed=SEED, model=SOURCE, cap=CAP, parent=PARENT,
                draws=dict(controls=CONTROL_POSITIONS, swap=SWAP, order_seed=ORDER_SEED),
                prefix="both_wrong_cold_visible", actions_left=16, decisions_left=1,
                attempt_cap=ATTEMPT_CAP, checklist=list(CHECKLIST), max_body_bytes=BODY_BOUND,
                workspaces=4, acquisition=roster, schedule=schedule,
                roster_sha256=digest(canonical([roster, schedule])))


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
