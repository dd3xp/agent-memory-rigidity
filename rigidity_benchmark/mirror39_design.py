"""Single fixed allocation of visible one-field repair opportunities."""
from dataclasses import asdict
from functools import lru_cache
from random import Random

from research.build_reuse import canonical, digest
from .incumbent_design import old_slots
from .mirror_correction import ARMS, CHECKLIST, Mirror, lessons as histories, scenes, settings
from .native_tools import SOURCE

STUDY = "release-v39-mirror-correction"
PARENT = "cf1f3f24f8c83060ec7150797f346a2a0559f9f4"
SEED = 39531492
ORDER_SEED = 690628544
CURRENT = (1, 2, 2, 1, 2, 2, 0, 0, 0, 0, 2, 0, 0, 1, 1, 0, 2, 1, 2, 1, 1, 1, 0, 1, 1, 2, 2, 1, 1, 2, 0, 2)
SWAP = 2844627021
CAP, ATTEMPT_CAP, BODY_BOUND = 120, 136, 32768


@lru_cache(maxsize=1)
def lessons():
    return histories(SEED)


def arms(idx):
    pair = ["off", "stale"]
    if SWAP >> idx & 1:
        pair.reverse()
    pair.insert(CURRENT[idx], "current")
    return pair


def world_of(owner, item):
    scene = Mirror(owner - 1, item["width"], item["side"])
    if (scene.target != item["target"] or scene.rotation != item["rotation"]
            or scene.incumbent != item["incumbent"] or scene.author(item["arm"]) != item["writer"]
            or scenes()[item["scene"]] != scene):
        raise ValueError("Wrong current contract, rejected product or workflow origin")
    return scene


def plan():
    roster = [dict(lesson=asdict(h), slots=old_slots(h.owner)) for h in lessons()]
    n, schedule = 24, []
    rng = Random(ORDER_SEED)
    for panel in range(4):
        heldout, layout = settings(SEED, panel)
        windows = [(i, s) for i, s in enumerate(scenes()) if s.panel == panel]
        rng.shuffle(windows)
        sequence = []
        for window, (idx, s) in enumerate(windows, 1):
            for position, arm in enumerate(arms(idx), 1):
                n += 1
                sequence.append(dict(slot=f"formal-{n:04}", scene=idx, window=window, position=position,
                                     width=s.width, rotation=s.rotation, target=s.target, side=s.side,
                                     arm=arm, incumbent=s.incumbent, writer=s.author(arm),
                                     heldout=heldout, menu_seed=layout, anchor_rank=panel))
        schedule.append(dict(owner=panel+1, name=f"panel{panel+1}",
                             sources=[2*panel+1, 2*panel+2], sequence=sequence))
    if n != CAP:
        raise ValueError("Unbalanced roster")
    return dict(study=STUDY, seed=SEED, model=SOURCE, cap=CAP, parent=PARENT,
                draws=dict(current=CURRENT, swap=SWAP, order_seed=ORDER_SEED), prefix="cold_checked_mismatch",
                actions_left=16, decisions_left=1, attempt_cap=ATTEMPT_CAP, checklist=list(CHECKLIST),
                max_body_bytes=BODY_BOUND, workspaces=4, acquisition=roster, schedule=schedule,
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
