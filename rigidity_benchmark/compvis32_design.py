"""Prospective assignment of failed-argument displays and old workflow sources."""
from dataclasses import asdict
from functools import lru_cache
from random import Random

from research.build_reuse import canonical, digest
from .crossed_history_control import layout_seed
from .diversity_design import aliases
from .incumbent_design import old_slots
from .native_tools import SOURCE
from .selective_graph import METHODS
from .receipt_visibility_control import ARMS, EDGES
from .competing_visibility_control import CompetingWorld as World, bundles
from .split_learning import Lesson
from .split_release import PAIRS

STUDY = "release-v32-competing-visibility"
PARENT = "3cfd21c9f40ddec787857bdeef8ab1fc67f791ec"
SEED = 32581237
CAP, ATTEMPT_CAP, BODY_BOUND = 216, 232, 32768
# Each directed goal gets one display coin and a common within-block order.
DRAWS = dict(goal=38896, display=4033515811, order="10404254024555145343351224155333")


def past_names(panel):
    return Random(SEED+panel).sample([f"w{i}" for i in range(8)], 2)


@lru_cache(maxsize=1)
def lessons():
    """Independent old files, same two workspace names for both authors of a panel."""
    result = []
    for panel in range(4):
        for source in EDGES[panel]:
            seeds = []
            for j, name in enumerate(past_names(panel)):
                start = SEED + 1000 + 500*(2*len(result)+j)
                seeds.append(next(s for s in range(start, start+450)
                                  if aliases(s+37, 1)[METHODS[0]] == name))
            result.append(Lesson(len(result)+1, tuple(seeds), PAIRS[source]))
    return tuple(result)


def world_of(owner, item):
    world = World(owner-1, item["width"], item["side"])
    writer = world.writer(item["arm"])
    if (world.rotation != item["rotation"] or world.target != item["target"]
            or world.origins != (item["incumbent"],) or item["incumbent"] ^ 3 != world.stale
            or (None if writer is None else writer+1) != item["writer"]
            or type(item["visible"]) is not bool):
        raise ValueError("Exposure is inconsistent with its learning edge")
    return world


@lru_cache(maxsize=16)
def setting(i):
    panel, pos = divmod(i, 4)
    rank = (panel + pos) % 4
    seed = layout_seed(SEED + 10000 + 5000*i, set(past_names(panel)), rank)
    return dict(scene=i, width=pos+1, menu_seed=seed, heldout=SEED+i, anchor_rank=rank)


def plan():
    roster = [dict(lesson=asdict(h), slots=old_slots(h.owner)) for h in lessons()]
    rng = Random(SEED+117)
    groups, n = [], 24
    for panel in range(4):
        units = [4*panel+j for j in range(4)]
        rng.shuffle(units)
        sequence = []
        for window, i in enumerate(units, 1):
            for period in range(2):
                side = period ^ (DRAWS["goal"] >> i & 1)
                idx = 2*i+side
                world = World(panel, i % 4+1, side)
                settings = bundles(int(DRAWS["order"][idx]), bool(DRAWS["display"] >> idx & 1))
                for step, (arm, shown) in enumerate(settings):
                    pair = 3*idx + ARMS.index(arm)
                    writer = world.writer(arm)
                    n += 1
                    sequence.append(dict(slot=f"formal-{n:04}", window=window, period=period+1,
                                         position=step % 3+1, pair=pair, offset=step//3, side=side,
                                         visible=shown, arm=arm, incumbent=world.origins[0],
                                         target=world.target, rotation=world.rotation,
                                         writer=None if writer is None else writer+1, **setting(i)))
        groups.append(dict(owner=panel+1, name=f"panel{panel+1}",
                           sources=[2*panel+1, 2*panel+2], sequence=sequence))
    if n != CAP:
        raise ValueError("Changed allocation")
    return dict(study=STUDY, seed=SEED, model=SOURCE, cap=CAP, parent=PARENT, draws=dict(DRAWS),
                prefix="mismatch_cold_checked_no_old_facts", actions_left=16, attempt_cap=ATTEMPT_CAP,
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
