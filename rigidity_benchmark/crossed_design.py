"""Reverse the present requirement on shared files while holding both histories fixed."""
from dataclasses import asdict
from functools import lru_cache
from itertools import product
from random import Random

from research.build_reuse import canonical, digest
from .crossed_history_control import layout_seed
from .diversity_design import WIDTHS, aliases
from .incumbent_design import OLD_STEPS, old_slots
from .native_tools import SOURCE
from .selective_graph import METHODS
from .split_control import edit_mask
from .split_learning import Lesson
from .split_release import PAIRS

STUDY = "release-v27-crossed"
PARENT = "0e9df56bc6ad101c52e67f0cf5417fcbc6eda97e"
SEED = 27151811
CAP = 240
ATTEMPT_CAP = 256
BODY_BOUND = 32768
EDGES = ((0, 1), (0, 2), (3, 2), (3, 1))
BLOCKS = EDGES + tuple((b, a) for a, b in EDGES)
VIEWS = ("none", "matched", "stale")


@lru_cache(maxsize=1)
def lessons():
    return tuple(Lesson(2*i+j+1, (s, s+1), PAIRS[order])
                 for i, edge in enumerate(BLOCKS)
                 for j, order in enumerate(edge)
                 for s in [SEED+5*i+2*j])


def plan():
    roster = [dict(lesson=asdict(h), slots=old_slots(h.owner)) for h in lessons()]
    order, views, turns = [Random(SEED+k) for k in (1, 2, 3)]
    ranks = list(range(4))
    Random(SEED+17).shuffle(ranks)
    ranks.extend([3-k for k in ranks])
    rotations = [j % 3 for j in range(len(BLOCKS))]
    turns.shuffle(rotations)
    n = len(roster)*len(OLD_STEPS)
    groups = []
    for i, (a, b) in enumerate(BLOCKS):
        previous = {aliases(s+37, 1)[METHODS[0]] for h in lessons()[2*i:2*i+2] for s in h.seeds}
        seed = layout_seed(SEED+5000*(i+1), previous, ranks[i])
        owner = {a: 2*i+1, b: 2*i+2}
        scenes = list(product((a, b), WIDTHS))
        order.shuffle(scenes)
        sequence = []
        for window, (target, width) in enumerate(scenes, 1):
            stale = a if target == b else b
            goal = edit_mask(PAIRS[stale], PAIRS[target])
            origins = dict(none=None, matched=owner[target], stale=owner[stale])
            for view in views.sample(VIEWS, 3):
                n += 1
                sequence.append(dict(slot=f"formal-{n:04}", goal=goal, window=window,
                                     width=width, rotation=rotations[i] if width > 1 else 0,
                                     target=target, stale=stale, arm=view, note_owner=origins[view]))
        groups.append(dict(name=f"b{i+1}", owner=i+1, sources=[owner[a], owner[b]], edge=[a, b],
                           anchor_rank=ranks[i], heldout=SEED+5*i+4, menu_seed=seed, sequence=sequence))
    if n != CAP:
        raise ValueError("Changed roster or study size")
    return dict(study=STUDY, seed=SEED, model=SOURCE, cap=CAP, parent=PARENT,
                prefix="paid_catalog_only", actions_left=19, attempt_cap=ATTEMPT_CAP,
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
