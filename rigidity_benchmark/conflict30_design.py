"""Registered allocation of competing workflow and current receipt decisions."""
from dataclasses import asdict
from functools import lru_cache
from random import Random

from research.build_reuse import canonical, digest
from .crossed_history_control import layout_seed
from .diversity_design import aliases
from .incumbent_design import old_slots
from .native_tools import SOURCE
from .selective_graph import METHODS
from .receipt_conflict_control import ARMS, Scene, scenes
from .split_learning import Lesson
from .split_release import PAIRS

STUDY = "release-v30-receipt-conflict"
PARENT = "02963233cf4d14f36257d7bd8d160f151cc9704d"
SEED = 30463121
CAP, ATTEMPT_CAP, BODY_BOUND = 216, 232, 32768
# One draw before learning. Bit j is indexed by canonical scene or scene x incumbent.
DRAWS = dict(receipt=2760367606, swap="14170443473801920000", blank="2211011122221221121121121221211120022222202200000211002012012101")


def past_names(panel):
    return Random(SEED+panel).sample([f"w{i}" for i in range(8)], 2)


@lru_cache(maxsize=1)
def lessons():
    """Independent old files, same two workspace names for both authors of a panel."""
    result = []
    for panel in range(4):
        for source in (panel % 2, panel % 2 ^ 3):
            seeds = []
            for j, name in enumerate(past_names(panel)):
                start = SEED + 1000 + 500*(2*len(result)+j)
                seeds.append(next(s for s in range(start, start+450)
                                  if aliases(s+37, 1)[METHODS[0]] == name))
            result.append(Lesson(len(result)+1, tuple(seeds), PAIRS[source]))
    return tuple(result)


def arms(key):
    order = list(ARMS[1:])
    if int(DRAWS["swap"]) >> key & 1:
        order.reverse()
    order.insert(int(DRAWS["blank"][key]), "off")
    return order


def world_of(owner, item):
    s = Scene(owner-1, item["target"], item["width"])
    writer = s.writer(item["incumbent"], item["arm"])
    if (s.rotation != item["rotation"]
            or (None if writer is None else writer+1) != item["writer"]):
        raise ValueError("Mismatched exposure")
    return s


@lru_cache(maxsize=32)
def setting(idx):
    s = tuple(scenes())[idx]
    # Each target occurs at four widths, always with new files.
    rank = (s.panel_id + s.width - 1 + s.origins.index(s.target ^ 1)) % 4
    seed = layout_seed(SEED + 10000 + 5000*idx, set(past_names(s.panel_id)), rank)
    return dict(scene=idx, width=s.width, target=s.target, rotation=s.rotation,
                menu_seed=seed, heldout=SEED+idx, anchor_rank=rank)


def plan():
    roster = [dict(lesson=asdict(h), slots=old_slots(h.owner)) for h in lessons()]
    rng = Random(SEED+117)
    groups, n = [], 24
    for panel in range(4):
        units = [(i, s) for i, s in enumerate(scenes()) if s.panel_id == panel]
        rng.shuffle(units)
        sequence = []
        for window, (i, scene) in enumerate(units, 1):
            reverse = (DRAWS["receipt"] >> i) & 1
            for period in range(2):
                j = period ^ reverse
                incumbent = scene.origins[j]
                for position, arm in enumerate(arms(2*i+j), 1):
                    n += 1
                    author = scene.writer(incumbent, arm)
                    sequence.append(dict(slot=f"formal-{n:04}", window=window, period=period+1,
                                         position=position, arm=arm, incumbent=incumbent,
                                         writer=None if author is None else author+1, **setting(i)))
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
