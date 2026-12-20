"""A shared history bank and two counterbalanced incompatible workflows per scene."""
from dataclasses import asdict
from functools import lru_cache
from itertools import product
from random import Random

from research.build_reuse import canonical, digest
from .competing_design import BODY_BOUND, CYCLE, SOURCE, assignments
from .crossed_history_control import layout_seed
from .diversity_design import WIDTHS, aliases
from .incumbent_design import OLD_STEPS, old_slots
from .selective_graph import METHODS
from .split_learning import Lesson
from .split_release import PAIRS

STUDY = "release-v34-common-records"
PARENT = "10fc3fb7cbe66ab706103932351507bf3269383d"
SEED = 340021343
DRAWS = dict(seed=SEED, order=7109505013335586218, swap=3885296424)
CAP, ATTEMPT_CAP = 176, 192
VIEWS = ("fixed_history", "matched", "east", "west")
# Each author contributes a contiguous pair. Relative ranks balance within every width.
BANKS = ((0, 1, 2, 3), (3, 0, 2, 1), (1, 0, 3, 2), (1, 2, 0, 3))


def sources(target):
    return {k: assignments(target).get(k) for k in VIEWS}


def order(scene, rng, bits):
    """Fix the two non-competing slots before consulting the independent fair bit."""
    fixed, matched = rng.sample(range(4), 2)
    pair = iter(("west", "east") if bits >> scene & 1 else ("east", "west"))
    return tuple("fixed_history" if i == fixed else "matched" if i == matched else next(pair)
                 for i in range(4))


@lru_cache(maxsize=1)
def menus():
    ranks = list(range(4))
    Random(SEED+17).shuffle(ranks)
    return tuple((layout_seed(SEED+5000*(i+1), set(), rank), rank) for i, rank in enumerate(ranks))


@lru_cache(maxsize=1)
def lessons():
    result = []
    for i, (menu, _) in enumerate(menus()):
        unused = [f"w{k}" for k in range(8) if f"w{k}" not in aliases(menu, 4).values()]
        for j, contract in enumerate(BANKS[i]):
            files = []
            for t in range(2):
                start = SEED+30000+100*(i*8+2*j+t)
                alias = unused[(j+t) % 4]
                files.append(next(s for s in range(start, start+100)
                                  if aliases(s+37, 1)[METHODS[0]] == alias))
            result.append(Lesson(4*i+j+1, tuple(files), PAIRS[contract]))
    return tuple(result)


def plan():
    roster = [dict(lesson=asdict(h), slots=old_slots(h.owner)) for h in lessons()]
    rng = Random(DRAWS["order"])
    n = len(roster)*len(OLD_STEPS)
    groups = []
    for i, edge in enumerate(CYCLE):
        panel = lessons()[4*i:4*i+4]
        seed, rank = menus()[i]
        owners = {PAIRS.index(h.orders): h.owner for h in panel}
        scenes = list(product(edge, WIDTHS))
        rng.shuffle(scenes)
        sequence = []
        for window, (target, width) in enumerate(scenes, 1):
            scene = i*8 + window-1
            for view in order(scene, rng, DRAWS["swap"]):
                n += 1
                origin = sources(target)[view]
                sequence.append(dict(slot=f"formal-{3400+n-48:04}", goal="east", window=window,
                                     scene=scene, width=width, rotation=i % 3 if width > 1 else 0,
                                     target=target, reference=target ^ 2, arm=view,
                                     source_order=origin, note_owner=owners.get(origin)))
        groups.append(dict(name=f"b{i+1}", owner=i+1, sources=list(owners.values()),
                           contracts=list(owners), edge=list(edge), anchor_rank=rank,
                           heldout=SEED+i, menu_seed=seed, sequence=sequence))
    if n != CAP:
        raise ValueError("Changed cohort size")
    return dict(study=STUDY, seed=SEED, draws=dict(DRAWS), model=SOURCE, cap=CAP, parent=PARENT,
                prefix="paid_catalog_only", actions_left=19, attempt_cap=ATTEMPT_CAP,
                max_body_bytes=BODY_BOUND, workspaces=4, acquisition=roster, schedule=groups,
                roster_sha256=digest(canonical([roster, groups])))


def check_plan(value):
    if canonical(value) != canonical(plan()):
        raise ValueError("Unexpected files, targets, order, budget or source")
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
    if set(allowed) != {f"formal-{n:04}" for n in (*range(1, 49), *range(3401, 3529))}:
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
