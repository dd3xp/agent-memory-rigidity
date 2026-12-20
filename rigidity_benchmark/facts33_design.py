"""Frozen order of 64 within-author, within-goal pairs on the v32 files."""
from random import Random
from threading import Lock
import json

from research.build_reuse import canonical, digest
from .compvis32_design import BODY_BOUND, SOURCE, plan as source_plan

STUDY = "release-v33-facts-workflow"
PARENT = "ffb699b097df2f0f7c138ac1483a2318e032264b"
SEED = 2267598730
DRAWS = dict(goal=60762, role=504148789, note=17176849011584492497, seed=SEED)
CAP, ATTEMPT_CAP = 128, 144
ROLES = ("current", "stale")


def plan():
    source = source_plan()
    rng = Random(SEED)
    groups = []
    n = 0
    for panel in source["schedule"]:
        reference = {(r["scene"], r["side"], r["arm"]): r
                     for r in panel["sequence"] if not r["visible"] and r["arm"] in ROLES}
        scenes = sorted({k[0] for k in reference})
        rng.shuffle(scenes)
        sequence = []
        for window, scene in enumerate(scenes, 1):
            for period in range(2):
                side = period ^ (DRAWS["goal"] >> scene & 1)
                goal = 2*scene+side
                for position in range(2):
                    role = position ^ (DRAWS["role"] >> goal & 1)
                    pair = 2*goal+role
                    old = reference[scene, side, ROLES[role]]
                    for offset in range(2):
                        n += 1
                        augmented = bool(offset ^ (DRAWS["note"] >> pair & 1))
                        sequence.append(dict(old, slot=f"formal-{3300+n:04}", pair=pair, window=window,
                                             period=period+1, position=position+1, offset=offset,
                                             augmented=augmented))
        groups.append(dict(panel, sequence=sequence))
    return dict(study=STUDY, seed=SEED, parent=PARENT, draws=dict(DRAWS), model=SOURCE,
                source_study=source["study"], source_plan_sha256=digest(canonical(source)),
                cap=CAP, attempt_cap=ATTEMPT_CAP, max_body_bytes=BODY_BOUND, actions_left=16,
                workspaces=4, acquisition=[], schedule=groups, roster_sha256=digest(canonical(groups)))


def check_plan(value):
    if canonical(value) != canonical(plan()):
        raise ValueError("Changed source, assignment or budget")
    return digest(canonical(value))


def allowed_slots(value):
    check_plan(value)
    allowed = {}
    for group in value["schedule"]:
        for item in group["sequence"]:
            tags = {k: v for k, v in item.items() if k != "slot"}
            allowed[item["slot"]] = dict(model=SOURCE, phase="evaluation", block=group["owner"],
                                         folder=group["name"], **tags)
    if set(allowed) != {f"formal-{3301+i:04}" for i in range(CAP)}:
        raise ValueError("Wrong transfer roster")
    return allowed


def bounded_sender(send):
    """Bound all physical sends, including byte-identical retries. One fresh worker."""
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
