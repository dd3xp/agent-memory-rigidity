"""Eight independent learning histories. One coin per actual comparison."""
from dataclasses import asdict
from random import Random

from research.build_reuse import canonical, digest
from .native_tools import SOURCE
from .selective_design import challenger
from .split_learning import Assignment, Lesson, enrollment
from .split_release import PAIRS
from .split_tools import FINAL


STUDY = "release-v21-incumbent"
PARENT = "40ce09f0a6066b428a9f5869ab21d2d856c8f498"
SEED = 21093461
CAP = 216
OWNERS = 8
ARMS = ("facts", "note")
GOALS = ("neither", "east", "west")
OLD_STEPS = (f"0-{FINAL}", f"1-{FINAL}", "write")


def assignments():
    return [Assignment(Lesson(i, (SEED+3*i, SEED+3*i+1), PAIRS[(i-1) % 4]),
                       SEED+3*i+2, SEED+500+i) for i in range(1, OWNERS+1)]


def old_slots(owner):
    return {f"old-{owner}-{label}": f"formal-{(owner-1)*3+j:04}"
            for j, label in enumerate(OLD_STEPS, 1)}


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
    order, coin = Random(SEED+2), Random(SEED+3)
    n = OWNERS * len(OLD_STEPS)
    for g in groups:
        goals = list(GOALS)
        order.shuffle(goals)
        g["goals"] = goals
        sequence = []
        for goal in goals:
            for arm in ARMS if coin.getrandbits(1) else reversed(ARMS):
                n += 1
                sequence.append(dict(slot=f"formal-{n:04}", goal=goal, arm=arm))
        g["sequence"] = sequence
    if n != CAP:
        raise ValueError("Changed study size")
    return dict(study=STUDY, seed=SEED, model=SOURCE, cap=CAP, parent=PARENT,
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
