"""Four workspaces throughout. Randomize method diversity and access to a workflow."""
from dataclasses import asdict
from functools import lru_cache
from random import Random

from research.build_reuse import canonical, digest
from .incumbent_design import OLD_STEPS, old_slots
from .native_tools import SOURCE
from .selective_graph import EDITS as GOALS, METHODS
from .split_control import edit_mask
from .split_learning import Assignment, Lesson, enrollment
from .split_release import PAIRS
from .strategy_lab import MINIMUM, offers

STUDY = "release-v26-diversity"
PARENT = "fb7100e1747befff2c72d6960adbdca8a36202fa"
SEED = 26142113
CAP = 280
ATTEMPT_CAP = 288
BODY_BOUND = 32768
OWNERS = 8
VIEWS = ("facts", "note")
WIDTHS = (1, 2, 3, 4)


def target_for(old, goal):
    target, = (x for x in PAIRS if edit_mask(old, x) == goal)
    return target


def aliases(seed, width):
    return {op: f"w{j}" for j, (op, fee) in enumerate(offers(seed, "fixed", width)) if fee == MINIMUM}


def menu_seed(owner, lessons, rank):
    prior = {aliases(k+37, 1)[METHODS[0]] for k in lessons}
    start = SEED + 5000 * owner
    for k in range(start, start + 5000):
        ids = aliases(k, 4)
        if not prior.intersection(ids.values()) and sorted(ids.values())[rank] == ids[METHODS[0]]:
            return k
    raise ValueError("No disjoint menu at the requested rank")


@lru_cache(maxsize=1)
def assignments():
    ranks = list(range(4))
    Random(SEED+17).shuffle(ranks)
    items = []
    for i, rank in enumerate(ranks + [3-r for r in ranks]):
        k = SEED + 3*i
        lesson = Lesson(i+1, (k, k+1), PAIRS[i % 4])
        items.append(Assignment(lesson, k+2, menu_seed(i+1, lesson.seeds, rank)))
    return tuple(items)


def plan():
    roster = assignments()
    groups = []
    order, views, widths, rotations = [Random(SEED+k) for k in (1, 2, 3, 4)]
    n = OWNERS * len(OLD_STEPS)
    for person in roster:
        owner = person.lesson.owner
        goals = list(GOALS)
        order.shuffle(goals)
        shifts = dict(zip(GOALS[1:], rotations.sample(range(3), 3), strict=True))
        shifts["neither"] = rotations.randrange(3)
        sequence = []
        for goal in goals:
            windows = [views.sample(VIEWS, 2) for _ in WIDTHS]
            for j, width in enumerate(widths.sample(WIDTHS, 4)):
                for arm in windows[j]:
                    n += 1
                    sequence.append(dict(slot=f"formal-{n:04}", goal=goal, window=j+1, arm=arm,
                                         width=width, rotation=shifts[goal] if width > 1 else 0))
        groups.append(dict(name=f"h{owner}", owner=owner, goals=goals, sequence=sequence))
    if n != CAP:
        raise ValueError("Changed study size")
    return dict(study=STUDY, seed=SEED, model=SOURCE, cap=CAP, parent=PARENT,
                prefix="paid_catalog_only", actions_left=19, attempt_cap=ATTEMPT_CAP,
                max_body_bytes=BODY_BOUND, workspaces=4,
                roster_sha256=enrollment(list(roster), cache="cold"),
                acquisition=[dict(**asdict(p), slots=old_slots(p.lesson.owner)) for p in roster],
                schedule=groups)


def check_plan(value):
    if canonical(value) != canonical(plan()):
        raise ValueError("Enrollment, grouping or allocation changed")
    return digest(canonical(value))


def allowed_slots(value):
    check_plan(value)
    allowed = {slot: dict(model=SOURCE, phase="acquisition", block=p["lesson"]["owner"])
               for p in value["acquisition"] for slot in p["slots"].values()}
    for group in value["schedule"]:
        for item in group["sequence"]:
            allowed[item["slot"]] = dict(model=SOURCE, phase="evaluation", block=group["owner"],
                                         arm=item["arm"], folder=group["name"], goal=item["goal"],
                                         width=item["width"], rotation=item["rotation"], window=item["window"])
    if set(allowed) != {f"formal-{n:04}" for n in range(1, CAP+1)}:
        raise ValueError("Wrong slot set")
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
