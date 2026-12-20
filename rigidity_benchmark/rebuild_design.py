"""Eight fresh histories. Permute the three presentations independently within each state."""
from dataclasses import asdict
from random import Random

from research.build_reuse import canonical, digest
from .native_tools import SOURCE
from .selective_design import challenger
from .split_learning import Assignment, Lesson, enrollment
from .split_release import PAIRS
from .incumbent_design import OLD_STEPS, old_slots


STUDY = "release-v23-rebuild"
PARENT = "6c207282aa62e12063e94b042a67fa3ac249441a"
SEED = 23112961
CAP = 312
ATTEMPT_CAP = 336
BODY_BOUND = 32768
OWNERS = 8
ARMS = ("facts", "record", "note")
GOALS = ("neither", "east", "west")


def assignments():
    return [Assignment(Lesson(i, (SEED+3*i, SEED+3*i+1), PAIRS[(i-1) % 4]),
                       SEED+3*i+2, SEED+500+i) for i in range(1, OWNERS+1)]


def plan():
    roster = assignments()
    groups = []
    for person in roster:
        owner = person.lesson.owner
        for width in range(1, 5):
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
            arms = list(ARMS)
            permutation.shuffle(arms)
            for arm in arms:
                n += 1
                sequence.append(dict(slot=f"formal-{n:04}", goal=goal, arm=arm))
        g["sequence"] = sequence
    if n != CAP:
        raise ValueError("Changed study size")
    return dict(study=STUDY, seed=SEED, model=SOURCE, cap=CAP, parent=PARENT,
                prefix="empty_inspected", actions_left=19, attempt_cap=ATTEMPT_CAP, max_body_bytes=BODY_BOUND,
                roster_sha256=enrollment(roster, cache="cold"),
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
