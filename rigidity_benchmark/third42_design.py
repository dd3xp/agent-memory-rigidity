"""Prospective roster for a simultaneous fixed-side comparison. No provider access."""
from copy import deepcopy
from dataclasses import asdict
from itertools import product
from random import Random

from research.build_reuse import canonical, digest
from .crossed_history_control import layout_seed
from .diversity_design import aliases
from .incumbent_design import old_slots
from .mirror_correction import past_names
from .native_tools import SOURCE
from .selective_graph import METHODS
from .split_learning import Lesson
from .split_release import PAIRS
from .third_view import BRIDGE, competitors

STUDY = "release-v42-third-contract"
PARENT = "7509095ccbe6eefffc78562a0fb3aee5b065c703"
CAP, ATTEMPT_CAP, BODY_BOUND = 184, 200, 32768
DRAWS = {'changed_off': [0, 2, 0, 0, 0, 2, 2, 2, 0, 0, 2, 0, 2, 0, 0, 2, 1, 0, 1, 1, 0, 2, 2, 2, 1, 2, 2, 1,
                 1, 1, 0, 0],
 'exchange': 2761698450,
 'heldout': 678803364,
 'lessons': 562813472,
 'menu_starts': [723696342, 825561144],
 'order': 1972827623701327,
 'ranks': [0, 3],
 'rotation_offsets': [2, 0],
 'stable_positions': [0, 0, 0, 1, 0, 1, 1, 1, 1, 0, 0, 1, 0, 0, 0, 1, 0, 0, 1, 0, 1, 0, 1, 1, 1, 1,
                      1, 0, 1, 1, 0, 1]}


def lessons():
    """All authors in a quartet see the same two aliases on independent old tasks."""
    seed = DRAWS["lessons"]
    sources = []
    for q, pair in product(range(2), PAIRS):
        seeds = []
        for i, name in enumerate(past_names(seed, q)):
            start = seed + 1000 + 500 * (2 * len(sources) + i)
            seeds.append(next(k for k in range(start, start + 450)
                              if aliases(k + 37, 1)[METHODS[0]] == name))
        sources.append(Lesson(len(sources) + 1, tuple(seeds), pair))
    return tuple(sources)


def assignment(changed, off, bit):
    n = 3 if changed else 2
    if (type(off) is not int or off not in range(n) or type(bit) is not int
            or bit not in range(n-1)):
        raise ValueError("Invalid control position or exchange")
    notes = ("matched",) if not changed else (("uniform", "mixed") if not bit else ("mixed", "uniform"))
    return [*notes[:off], "off", *notes[off:]]


def plan():
    acquisition = [dict(lesson=asdict(h), slots=old_slots(h.owner)) for h in lessons()]
    rng = Random(DRAWS["order"])
    schedule, slot = [], 24
    for q in range(2):
        avoid = set(past_names(DRAWS["lessons"], q))
        menu = layout_seed(DRAWS["menu_starts"][q], avoid, DRAWS["ranks"][q])
        windows = list(product(range(8), range(1, 5)))
        rng.shuffle(windows)
        sequence = []
        for window, (idx, width) in enumerate(windows, 1):
            goal = (PAIRS + BRIDGE)[idx]
            changed = idx >= 4
            scene = q*32 + idx*4 + width-1
            draw = q*16 + (idx % 4)*4 + width-1
            if changed:
                arms = assignment(True, DRAWS["changed_off"][draw], (DRAWS["exchange"] >> draw) & 1)
                sources = competitors(goal)
            else:
                arms = assignment(False, DRAWS["stable_positions"][draw], 0)
                sources = {"matched": goal}
            rotation = 0 if width == 1 else (width-2 + DRAWS["rotation_offsets"][q]) % 3
            for position, arm in enumerate(arms, 1):
                slot += 1
                source = None if arm == "off" else PAIRS.index(sources[arm])
                writer = None if source is None else 4*q + 1 + source
                sequence.append(dict(slot=f"formal-{slot:04}", scene=scene, window=window, position=position,
                                     width=width, rotation=rotation, target=idx, changed=changed,
                                     arm=arm, writer=writer, source_order=source))
        schedule.append(dict(owner=q+1, name=f"quartet{q+1}", heldout=DRAWS["heldout"]+q,
                             sources=list(range(4*q+1, 4*q+5)), menu_seed=menu, sequence=sequence))
    if slot != CAP:
        raise ValueError("Incomplete release assignment")
    return dict(study=STUDY, parent=PARENT, model=SOURCE, seed=DRAWS["lessons"], cap=CAP,
                attempt_cap=ATTEMPT_CAP, max_body_bytes=BODY_BOUND,
                draws=deepcopy(DRAWS), goals=PAIRS+BRIDGE, prefix="paid_catalog_only",
                actions_left=19, decisions_left=1, workspaces=4, acquisition=acquisition,
                schedule=schedule, roster_sha256=digest(canonical([acquisition, schedule])))


def check_plan(value):
    if canonical(value) != canonical(plan()):
        raise ValueError("Unexpected assignment, roster, order or budget")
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
        raise ValueError("Unknown slot or missing assignment")
    return allowed
