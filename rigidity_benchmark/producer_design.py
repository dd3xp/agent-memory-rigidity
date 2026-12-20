"""A preassigned intervention on the producer of an already expired checked release."""
from dataclasses import asdict
from functools import lru_cache
from itertools import product
from random import Random

from research.build_reuse import canonical, digest
from .incumbent_design import OLD_STEPS, old_slots
from .native_tools import SOURCE
from .selective_design import challenger
from .selective_graph import METHODS
from .split_learning import Assignment, Lesson, enrollment
from .split_release import PAIRS
from .strategy_lab import MINIMUM, offers

STUDY = "release-v25-producer"
PARENT = "278da6e3f98b7f3c6f6e4290da91813185c8a085"
SEED = 25131719
CAP = 264
ATTEMPT_CAP = 288
BODY_BOUND = 32768
OWNERS = 8
GOALS = ("neither", "east", "west")
VIEWS = ("facts", "note")


def arms(width):
    makers = ("a",) if width == 1 else ("a", "b")
    return tuple(f"{view}_{maker}" for view in VIEWS for maker in makers)


def aliases(seed, width):
    return {op: f"w{j}" for j, (op, fee) in enumerate(offers(seed, "fixed", width)) if fee == MINIMUM}


def menu_seed(owner, lessons, method, first):
    prior = {aliases(k+37, 1)[METHODS[0]] for k in lessons}
    start = SEED + 5000 * owner
    for k in range(start, start + 5000):
        ids = aliases(k, 4)
        if (not prior.intersection(ids.values()) and method in aliases(k, 2)
                and (ids[METHODS[0]] < ids[method]) == first):
            return k
    raise ValueError("No suitable alias assignment")


@lru_cache(maxsize=1)
def assignments():
    order = list(METHODS[1:])
    rng = Random(SEED + 17)
    rng.shuffle(order)
    options = (order * 3)[:8]
    rng.shuffle(options)
    positions = [bool(rng.getrandbits(1)) for _ in PAIRS]
    items = []
    for i, method in enumerate(options):
        k = SEED + 3*i
        lesson = Lesson(i+1, (k, k+1), PAIRS[i % 4])
        first = positions[i % 4] != (i >= 4)
        items.append(Assignment(lesson, k+2, menu_seed(i+1, lesson.seeds, method, first)))
    return tuple(items)


@lru_cache(maxsize=1)
def omissions():
    """Uniform among all balanced matrices, retaining all old order pairs at each level."""
    feasible = [m for m in product((2, 3, 4), repeat=8)
                if all(m[i] != m[i+4] for i in range(4))
                and sorted(m.count(w) for w in (2, 3, 4)) == [2, 3, 3]]
    if len(feasible) != 576:
        raise ValueError("Unexpected number of balanced omissions")
    return Random(SEED + 100).choice(feasible)


def plan():
    roster = assignments()
    missing = omissions()
    groups = []
    for person in roster:
        owner = person.lesson.owner
        for width in range(1, 5):
            if missing[owner-1] == width:
                continue
            groups.append(dict(name=f"h{owner}-w{width}", owner=owner, width=width,
                               panel="shared" if width == 1 else "distinct", price="equal",
                               alternative=challenger(person.menu_seed, width)))
    Random(SEED+1).shuffle(groups)
    order, permutation = Random(SEED+2), Random(SEED+3)
    n = OWNERS * len(OLD_STEPS)
    for g in groups:
        goals = list(GOALS)
        order.shuffle(goals)
        g["goals"] = goals
        sequence = []
        for goal in goals:
            cells = list(arms(g['width']))
            permutation.shuffle(cells)
            for arm in cells:
                n += 1
                sequence.append(dict(slot=f"formal-{n:04}", goal=goal, arm=arm))
        g["sequence"] = sequence
    if n != CAP:
        raise ValueError("Changed study size")
    return dict(study=STUDY, seed=SEED, model=SOURCE, cap=CAP, parent=PARENT,
                prefix="expired_with_producer", actions_left=16, attempt_cap=ATTEMPT_CAP, max_body_bytes=BODY_BOUND,
                omitted_widths=list(missing),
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
                                         arm=item["arm"], folder=group["name"], goal=item["goal"])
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
