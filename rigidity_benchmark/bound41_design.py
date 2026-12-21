"""Fixed-file transfer panel with two independently assigned one-stream errors."""
from itertools import product
from random import Random

from research.build_reuse import canonical, digest
from .crossed_history_control import layout_seed
from .mirror_correction import past_names
from .pair36_design import ATTEMPT_CAP, BODY_BOUND, CAP, SOURCE, WIDTHS, bounded_sender
from .split_control import edit_mask
from .split_release import PAIRS
from .symmetric40_design import ARMS, SEED, STUDY as HISTORY, plan as previous

STUDY = "release-v41-bound-release"
PARENT = "a6963ae8a672c49ee7850d8c07c4fb5e3637a219"
DRAWS = {'exchange': 2076268474,
 'files': 417500756,
 'menu_starts': [427955234, 435800293],
 'order': 5406286376527200,
 'ranks': [3, 1],
 'rotation_offsets': [1, 2],
 'slots': [[3, 1], [2, 0], [3, 1], [2, 1], [0, 3], [2, 0], [0, 2], [0, 1], [2, 3], [1, 3], [0, 2],
           [2, 3], [3, 0], [3, 2], [0, 1], [2, 3], [2, 3], [2, 1], [1, 3], [3, 2], [0, 3], [1, 3],
           [0, 1], [1, 3], [2, 0], [2, 0], [2, 0], [1, 3], [3, 1], [2, 3], [2, 1], [0, 2]]}


def assignment(positions, bit):
    off, matched = positions
    if off == matched or {off, matched} - set(range(4)) or bit not in (0, 1):
        raise ValueError("Invalid allocation")
    pair = iter(("B", "A") if bit else ("A", "B"))
    return ["off" if i == off else "matched" if i == matched else next(pair) for i in range(4)]


def plan():
    before = previous()
    rng = Random(DRAWS["order"])
    schedule, slot = [], 5000
    for panel, old in enumerate(before["schedule"]):
        group = {k: old[k] for k in ("owner", "name", "sources")}
        menu = layout_seed(DRAWS["menu_starts"][panel], set(past_names(SEED, panel)), DRAWS["ranks"][panel])
        windows = list(product(range(4), WIDTHS))
        rng.shuffle(windows)
        sequence = []
        for window, (target, width) in enumerate(windows, 1):
            scene = panel*16 + 4*target + width - 1
            arms = assignment(DRAWS["slots"][scene], (DRAWS["exchange"] >> scene) & 1)
            rotation = 0 if width == 1 else (width - 2 + DRAWS["rotation_offsets"][panel]) % 3
            for position, arm in enumerate(arms, 1):
                slot += 1
                source = None if arm == "off" else (target ^ {"A": 1, "B": 2, "matched": 0}[arm])
                writer = None if source is None else group["sources"][source]
                sequence.append(dict(slot=f"formal-{slot:04}", scene=scene, window=window, position=position,
                                     writer=writer, source_order=source, width=width, rotation=rotation,
                                     arm=arm, target=target, reference=0, goal=edit_mask(PAIRS[0], PAIRS[target])))
        schedule.append(dict(**group, heldout=DRAWS["files"] + panel, menu_seed=menu, sequence=sequence))
    if slot != 5000+CAP or len(schedule) != 2:
        raise ValueError("Unexpected panel or decision count")
    return dict(study=STUDY, parent=PARENT, history_source=HISTORY, previous_design=digest(canonical(before)),
                draws=dict(DRAWS), seed=DRAWS["files"], model=SOURCE, cap=CAP, attempt_cap=ATTEMPT_CAP,
                max_body_bytes=BODY_BOUND, actions_left=19, decisions_left=1, workspaces=4,
                prefix="paid_catalog_only", schedule=schedule, roster_sha256=digest(canonical(schedule)))


def check_plan(value):
    if canonical(value) != canonical(plan()):
        raise ValueError("File, history, order, or budget drift")
    return digest(canonical(value))


def allowed_slots(value):
    check_plan(value)
    allowed = {}
    for group in value["schedule"]:
        for item in group["sequence"]:
            tags = {k: v for k, v in item.items() if k != "slot"}
            allowed[item["slot"]] = dict(model=SOURCE, phase="evaluation", block=group["owner"],
                                         folder=group["name"], **tags)
    if set(allowed) != {f"formal-{n:04}" for n in range(5001, 5129)}:
        raise ValueError("Unregistered decision")
    return allowed


def verify_checkpoints(locked, rows, decisions, checkpoints):
    """The only outputs are one frozen assignment and its ordered transfer decisions."""
    roster = plan()
    names = list(allowed_slots(roster))
    hashes = locked["inputs"]
    if (locked["roster"] != roster["roster_sha256"] or set(hashes) != set(names)
            or [r["slot"] for r in rows] != names
            or any(len(s) != 64 or set(s)-set("0123456789abcdef") for s in hashes.values())):
        raise ValueError("Incomplete assignment")
    if set(checkpoints) != {"locked.json", *(s+".json" for s in names)} or checkpoints["locked.json"] != locked:
        raise ValueError("Unexpected or missing checkpoint")
    if len(decisions) != CAP or {c["slot"]: c["request_sha256"] for c in decisions} != hashes:
        raise ValueError("Unbound decisions")
    if any(checkpoints[r["slot"]+".json"] != r for r in rows):
        raise ValueError("Checkpoint differs from report")
    return len(rows)
