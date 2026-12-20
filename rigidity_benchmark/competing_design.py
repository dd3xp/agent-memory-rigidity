"""Rotate four histories over two targets and four processing widths on shared files."""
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
from .split_learning import Lesson
from .split_release import PAIRS

STUDY = "release-v28-competing"
PARENT = "1e2adeb7c89aba1625a0e2f09d5572d61b708f7b"
SEED = 28728448
CAP = 208
ATTEMPT_CAP = 224
BODY_BOUND = 32768
CYCLE = ((0, 1), (1, 3), (3, 2), (2, 0))
VIEWS = ("none", "matched", "east", "west", "both")


def assignments(target):
    """PAIRS order is binary East, West. No source label enters a request."""
    if type(target) is not int or target not in range(4):
        raise ValueError("Invalid present contract")
    return dict(none=None, matched=target, east=target ^ 2, west=target ^ 1, both=target ^ 3)


@lru_cache(maxsize=1)
def menus():
    ranks = list(range(4))
    Random(SEED+17).shuffle(ranks)
    return tuple((layout_seed(SEED+5000*(i+1), set(), rank), rank) for i, rank in enumerate(ranks))


def old_seed(panel, position, alias):
    start = SEED+30000+100*(panel*8+position)
    return next(s for s in range(start, start+100) if aliases(s+37, 1)[METHODS[0]] == alias)


@lru_cache(maxsize=1)
def lessons():
    result = []
    for i, (menu, _) in enumerate(menus()):
        available = [f"w{k}" for k in range(8) if f"w{k}" not in aliases(menu, 4).values()]
        for j in range(4):
            files = tuple(old_seed(i, 2*j+t, available[(j+t) % 4]) for t in range(2))
            result.append(Lesson(4*i+j+1, files, PAIRS[(i+j) % 4]))
    return tuple(result)


def plan():
    roster = [dict(lesson=asdict(h), slots=old_slots(h.owner)) for h in lessons()]
    order, views = Random(SEED+1), Random(SEED+2)
    n = len(roster)*len(OLD_STEPS)
    groups = []
    for i, edge in enumerate(CYCLE):
        panel = lessons()[4*i:4*i+4]
        seed, rank = menus()[i]
        owners = {PAIRS.index(h.orders): h.owner for h in panel}
        scenes = list(product(edge, WIDTHS))
        order.shuffle(scenes)
        sequence = []
        for window, (target, width) in enumerate(scenes, 1):
            options = assignments(target)
            for view in views.sample(VIEWS, len(VIEWS)):
                n += 1
                origin = options[view]
                # All five positions use the very same graph coordinates.
                sequence.append(dict(slot=f"formal-{n:04}", goal="east", window=window,
                                     width=width, rotation=i % 3 if width > 1 else 0,
                                     target=target, reference=options["east"], arm=view,
                                     source_order=origin, note_owner=owners.get(origin)))
        groups.append(dict(name=f"b{i+1}", owner=i+1, sources=list(owners.values()),
                           contracts=list(owners), edge=list(edge), anchor_rank=rank,
                           heldout=SEED+i, menu_seed=seed, sequence=sequence))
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
