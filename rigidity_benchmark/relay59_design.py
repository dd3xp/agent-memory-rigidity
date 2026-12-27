"""Fixed intermediate state with one randomized, unselected relay substitution."""

from collections import Counter
from itertools import combinations, permutations
from random import Random
from secrets import randbelow

from research.build_reuse import canonical
from .relay57_design import ARMS, BINS, BODY_BOUND, SOURCE, flip, material, repairs, text
from .schedule_offers import require


STUDY = "release-v59-relay-rival"
PARENT = "806425fce89806bbf64bf59f3b7278ee98f47391"
ROLES = (0, 1, 2)
CELLS = tuple(permutations(ROLES, 2))
BLOCKS, LABELS = 2, 47
WRITERS = BLOCKS*len(ROLES)
PAIRS = WRITERS*len(CELLS)
CAP = 5*WRITERS+2*PAIRS
ATTEMPT_CAP = CAP+10


def invariant(s, first, second):
    swap = str.maketrans(first+second, second+first)
    return text(s.translate(swap)) == s


def fixed_rows(origin, old, fixes, goal):
    """Changing the identity of the rival must leave every filler individually fixed."""
    a, b = [f for i, f in enumerate(fixes) if i != goal]
    delta = flip(old, fixes[goal])
    rows = {2: [], 4: [], 6: []}
    for move in map(text, combinations(BINS, 6)):
        if move == old or not invariant(move, a, b) or len(flip(move, origin)) != 6:
            continue
        cost = len(flip(move, delta))
        if cost in rows:
            rows[cost].append(move)
    require([len(rows[k]) for k in (2, 4, 6)] == [7, 21, 24])
    return rows


def block(rng):
    # In template coordinates each fix exchanges a box on the right for one on the left.
    old, origin, fixes = "ABCDEF", "ABGH", ("CI", "DJ", "EK")
    starts = [s for s in map(text, combinations(BINS, 4)) if s != origin and len(flip(s, old)) == 6
              and all(len(flip(flip(s, old), f)) == 6 for f in fixes)
              and all(invariant(s, a, b) for a, b in combinations(fixes, 2))]
    require(len(starts) == 8)
    alphabet = list(BINS)
    rng.shuffle(alphabet)
    translate = str.maketrans(BINS, "".join(alphabet))

    def rename(s):
        return text(s.translate(translate))

    labels = [f"R{i:02d}" for i in rng.sample(range(10, 100), LABELS)]
    cells = {}
    for t in ROLES:
        pool = fixed_rows(origin, old, fixes, t)
        fillers = [rename(m) for k, n in ((2, 6), (4, 20), (6, 19)) for m in rng.sample(pool[k], n)]
        rng.shuffle(fillers)
        rival, *rest = rng.sample(labels[1:], LABELS-1)
        for j in ROLES:
            if j == t:
                continue
            other = rename(flip(flip(old, fixes[t]), fixes[j]))
            routes = {labels[0]: rename(old), rival: other, **dict(zip(rest, fillers, strict=True))}
            cells[t, j] = dict(routes=routes, rival=rival, selected=labels[0])
    return (rename(old), rename(origin), [rename(s) for s in rng.sample(starts, 2)],
            [rename(f) for f in fixes], cells)


def build(seed):
    require(type(seed) is str and len(seed) == 64 and set(seed) <= set("0123456789abcdef"))
    slots = iter(f"formal-{i:04}" for i in range(1, CAP+1))
    groups, scene = [], 0
    for i in range(BLOCKS):
        rng = Random(f"relay-rival-{seed}-{i}")
        old, origin, starts, fixes, cells = block(rng)
        label = cells[0, 1]["selected"]
        for role in rng.sample(ROLES, len(ROLES)):
            practice = [dict(slot=next(slots), follow=next(slots), assigned=False, initial=s,
                             routes={label: old}, target=flip(flip(s, old), fixes[role])) for s in starts]
            group = dict(owner=len(groups)+1, block=i+1, old=old, role=role, fixes=fixes,
                         practice=practice, write=next(slots), sequence=[])
            for t, j in rng.sample(CELLS, len(CELLS)):
                scene += 1
                for pos in (0, 1):
                    r = dict(slot=next(slots), follow=None, assigned=True, initial=origin,
                             target=flip(flip(origin, old), fixes[t]), changed=role != t,
                             scene=scene, position=pos, goal=t, visible=j, **cells[t, j])
                    group["sequence"].append(r)
            groups.append(group)
    require(next(slots, None) is None)
    return dict(study=STUDY, parent=PARENT, seed=seed, model=SOURCE, schedule=groups,
                attempt_cap=ATTEMPT_CAP, max_body_bytes=BODY_BOUND)


def lottery():
    return [randbelow(2) for _ in range(PAIRS)]


def assign(plan, allocation):
    require(type(allocation) is list and len(allocation) == PAIRS
            and all(type(i) is int and i in (0, 1) for i in allocation))
    return {r["slot"]: ARMS[allocation[r["scene"]-1] ^ r["position"]]
            for g in plan["schedule"] for r in g["sequence"]}


def allowed_slots(plan):
    require(canonical(build(plan["seed"])) == canonical(plan))
    slots = {}
    for group in plan["schedule"]:
        base = dict(model=SOURCE, block=group["owner"])
        slots[group["write"]] = dict(**base, phase="acquisition", stage="write")
        for r in group["practice"]:
            for k in ("slot", "follow"):
                slots[r[k]] = dict(**base, phase="acquisition", stage=k)
        for r in group["sequence"]:
            slots[r["slot"]] = dict(**base, phase="evaluation", stage="assigned",
                                    position=r["position"], scene=r["scene"])
    require(sorted(slots) == [f"formal-{i:04}" for i in range(1, CAP+1)])
    return slots


def qualification(plan):
    slots = allowed_slots(plan)
    shared = Counter()
    for g in plan["schedule"]:
        old, fixes = g["old"], g["fixes"]
        trained = {repairs(r, old) for r in g["practice"]}
        require(trained == {fixes[g["role"]]})
        orders = {(r["goal"], r["visible"]): r for r in g["sequence"][::2]}
        require(set(orders) == set(CELLS))
        for (t, j), r in orders.items():
            routes = r["routes"]
            other = orders[t, 3-t-j]
            diff = [k for k in routes if routes[k] != other["routes"][k]]
            require(diff == [r["rival"]] and routes[r["selected"]] == old)
            require(len(routes) == len(set(routes.values())) == LABELS)
            require(all(len(move) == 6 and len(flip(r["initial"], move)) == 6 for move in routes.values()))
            costs = {k: repairs(r, m) for k, m in routes.items()}
            require(Counter(map(len, costs.values())) == {2: 8, 4: 20, 6: 19})
            require(costs[r["selected"]] == fixes[t] and costs[r["rival"]] == fixes[j])
            require(fixes[3-t-j] not in costs.values() and len(r["target"]) == 6)
            require(all(len(costs[k]) == len(repairs(other, m)) for k, m in other["routes"].items()))
            require(all(x["initial"] != r["initial"] for x in g["practice"]))
            shared[canonical(material(r, r["selected"]))] += 1
    require(len(shared) == BLOCKS*len(CELLS) and set(shared.values()) == {3})
    return dict(study=STUDY, model_calls=0, old_jobs=2*WRITERS, histories=WRITERS,
                blocks=BLOCKS, heldout_pairs=PAIRS, possible_calls=len(slots), distinct_jobs=len(shared),
                substituted_rows=1, labels=LABELS, methods=LABELS, cheapest=8,
                control="same prefix, correct repair, goal, history, per-label cost and workflow exposure")
