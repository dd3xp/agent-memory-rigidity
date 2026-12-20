"""V19 roster. Pair the two local errors before comparing the two memory inputs."""
from collections import defaultdict
from dataclasses import asdict
from random import Random

from research.build_reuse import canonical, digest
from .native_tools import SOURCE
from .split_allocation import ARMS, allocation, cells
from .split_learning import Assignment, Lesson, enrollment
from .split_release import PAIRS
from .split_tools import LOOKUP, FINAL
from .strategy_lab import MINIMUM, offers

STUDY = "release-v19-selective"
PARENT = "cd4482fcc56c882a9787f4100c2b2e3495b792e9"
SEED = 19082317
CAP = 440
OWNERS = 8
OLD_STEPS = tuple(f"{i}-{phase}" for i in range(2) for phase in (LOOKUP, FINAL)) + ("write",)


def assignments():
    """Use two new lessons and one new target dataset per independent acquisition."""
    return [Assignment(Lesson(i, (SEED + 3*i, SEED + 3*i+1), PAIRS[(i-1) % 4]),
                       SEED + 3*i+2, SEED + 500+i) for i in range(1, OWNERS+1)]


def old_slots(owner):
    return {f"old-{owner}-{label}": f"formal-{(owner-1)*5+j:04}"
            for j, label in enumerate(OLD_STEPS, 1)}


def challenger(menu_seed, width):
    """Take the non-anchor present at width two. Nested menus preserve its alias."""
    if width == 1:
        return None
    choices = [(i, op) for i, (op, fee) in enumerate(offers(menu_seed, "fixed", 2))
               if op != "materialize" and fee == MINIMUM]
    (index, method), = choices
    if offers(menu_seed, "fixed", width)[index] != (method, MINIMUM):
        raise ValueError("Matched alternative missing")
    return f"w{index}"


def plan():
    roster = assignments()
    if allocation("compact")["decision_cap"] != CAP:
        raise ValueError("Invalid maximum")
    schedule = []
    for person in roster:
        owner = person.lesson.owner
        groups = defaultdict(list)
        for width, panel, price, goal, arm in cells("compact", owner - 1):
            if arm == ARMS[0]:
                groups[width, panel, price].append(goal)
        for (width, panel, price), goals in groups.items():
            name = f"h{owner}-{panel}-{width}-{price}"
            schedule.append(dict(name=name, owner=owner, width=width, panel=panel, price=price,
                                 alternative=challenger(person.menu_seed, width), goals=goals))
    Random(SEED+1).shuffle(schedule)
    goals, coins = Random(SEED+2), Random(SEED+3)
    number = OWNERS * len(OLD_STEPS)
    for group in schedule:
        goals.shuffle(group["goals"])
        # One coin for the whole set. In particular east and west cannot swap independently.
        order = ARMS if coins.getrandbits(1) else tuple(reversed(ARMS))
        seq = []
        for goal in group["goals"]:
            for arm in order:
                number += 1
                seq.append(dict(slot=f"formal-{number:04}", goal=goal, arm=arm))
        group["sequence"] = seq
    if number != CAP or len(schedule) != 72 or len({g["name"] for g in schedule}) != 72:
        raise ValueError("Incomplete or duplicated roster")
    return dict(study=STUDY, seed=SEED, model=SOURCE, cap=CAP,
                roster_sha256=enrollment(roster, cache="cold"),
                acquisition=[dict(**asdict(p), slots=old_slots(p.lesson.owner)) for p in roster],
                schedule=schedule)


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
