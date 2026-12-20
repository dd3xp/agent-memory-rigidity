"""Eight fresh histories. Permute four exposure and availability combinations per state."""
from dataclasses import asdict
from random import Random

from research.build_reuse import canonical, digest
from .native_tools import SOURCE
from .selective_design import challenger
from .split_learning import Assignment, Lesson, enrollment
from .split_release import PAIRS
from .incumbent_design import OLD_STEPS, old_slots


STUDY = "release-v24-availability"
PARENT = "ed857942f204082a6747858b990ef5fcc8ed87a5"
SEED = 24121377
CAP = 312
ATTEMPT_CAP = 336
BODY_BOUND = 32768
OWNERS = 8
ARMS = ("facts_keep", "facts_expired", "note_keep", "note_expired")
GOALS = ("neither", "east", "west")


def assignments():
    return [Assignment(Lesson(i, (SEED+3*i, SEED+3*i+1), PAIRS[(i-1) % 4]),
                       SEED+3*i+2, SEED+500+i) for i in range(1, OWNERS+1)]


def omissions():
    """At each width omit one complementary pair. Balance all adjacent and outer overlaps."""
    rng = Random(SEED + 100)
    phase = rng.randrange(2)
    result = {}
    for j in range(4):
        group = int(j in (1, 2)) ^ phase
        first, second = (1 + group, 3 + group)
        if rng.getrandbits(1):
            first, second = second, first
        result[j+1], result[j+5] = first, second
    return result


def plan():
    roster = assignments()
    missing = omissions()
    groups = []
    for person in roster:
        owner = person.lesson.owner
        for width in range(1, 5):
            if missing[owner] == width:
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
            arms = list(ARMS)
            permutation.shuffle(arms)
            for arm in arms:
                n += 1
                sequence.append(dict(slot=f"formal-{n:04}", goal=goal, arm=arm))
        g["sequence"] = sequence
    if n != CAP:
        raise ValueError("Changed study size")
    return dict(study=STUDY, seed=SEED, model=SOURCE, cap=CAP, parent=PARENT,
                prefix="checked_cold", actions_left=16, attempt_cap=ATTEMPT_CAP, max_body_bytes=BODY_BOUND,
                omitted_widths=[missing[i] for i in range(1, OWNERS+1)],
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
