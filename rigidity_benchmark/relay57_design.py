"""Two-stage routing with observable intermediate states, interchangeable depots and costly repairs."""

from collections import Counter
from itertools import combinations
from random import Random
from secrets import randbelow

from research.build_reuse import canonical
from .native_tools import SOURCE
from .schedule_offers import require


STUDY = "release-v57-relay-methods"
PARENT = "5bca6e564fff8fbd118ca57b8ea773bcdce5a6e7"
BINS = "ABCDEFGHIJKL"
# Six medium and twelve high-distance entries. Frequency spectrum is conserved
# when k changes at fixed n. Each number is a count of IDs with one transfer.
MULTIPLICITY = {
    (8, 3): ((2, 4), (1, 1, 2, 8)),
    (8, 5): ((1, 1, 2, 2), (4, 8)),
    (16, 3): ((3, 3), (1,)*12),
    (16, 5): ((1, 1, 1, 3), (1,)*9+(3,)),
}
MENUS = tuple((n, k, 20) for n, k in MULTIPLICITY) + ((8, 3, 28), (1, 0, 1))
CELLS = tuple((n, k, e, changed) for n, k, e in MENUS for changed in (False, True))
ARMS = ("procedure", "facts")
WRITERS = 3
PAIRS = WRITERS*len(CELLS)
CAP = WRITERS*5 + PAIRS*4
ATTEMPT_CAP, BODY_BOUND = 174, 32768


def text(values):
    return "".join(sorted(values))


def flip(left, right):
    return text(set(left) ^ set(right))


def graph(rng):
    labels = list(BINS)
    rng.shuffle(labels)
    base, new = text(labels[:6]), text(labels[:4]+labels[6:8])
    moves = list(map(text, combinations(BINS, 6)))
    rng.shuffle(moves)

    def costs(move):
        return (len(flip(move, base)), len(flip(move, new)))

    old = next(m for m in moves if costs(m) == (2, 6))
    moves = [m for m in moves if len(flip(m, old)) == 6]
    best = next(m for m in moves if costs(m) == (6, 2))
    middle = [m for m in moves if costs(m) == (4, 4)]
    far = [m for m in moves if costs(m) == (8, 8)]
    starts = [text(t) for t in combinations(BINS, 4)
              if len(flip(t, base)) == len(flip(t, new)) == 6]
    return (base, new), old, best, middle, far, rng.sample(starts, 3)


def layouts(rng, old, best, middle, far):
    names = [f"R{i:02d}" for i in sorted(rng.sample(range(10, 100), 28))]
    positions = list(range(20))
    rng.shuffle(positions)
    table = {}
    for (n, k), (a, b) in MULTIPLICITY.items():
        slots = [old, best]
        for pool, counts in ((middle, a), (far, b)):
            group = [pool[i] for i, count in enumerate(counts) for _ in range(count)]
            rng.shuffle(group)
            slots.extend(group)
        table[n, k, 20] = {names[i]: slots[positions[i]] for i in range(20)}
    table[8, 3, 28] = {**table[8, 3, 20], **dict(zip(names[20:], far[:4]*2, strict=True))}
    table[1, 0, 1] = {names[positions.index(0)]: old}
    return table


def build(seed):
    require(type(seed) is str and len(seed) == 64 and set(seed) <= set("0123456789abcdef"))
    slots = iter(f"formal-{i:04}" for i in range(1, CAP+1))
    groups = []
    scene = 0
    for owner in range(1, WRITERS+1):
        rng = Random(f"relay-{seed}-{owner}")
        goals, old, best, middle, far, inputs = graph(rng)
        routes = layouts(rng, old, best, middle, far)

        def order(cell, start):
            n, k, e, changed = cell
            return dict(slot=next(slots), follow=next(slots), methods=n, better=k, entries=e,
                        changed=changed, initial=start, target=flip(start, goals[int(changed)]),
                        routes=routes[n, k, e])

        practice = [order((1, 0, 1, False), inputs[0]), order((8, 3, 20, False), inputs[1])]
        g = dict(owner=owner, old=old, practice=practice, write=next(slots), sequence=[])
        for cell in rng.sample(CELLS, len(CELLS)):
            scene += 1
            for pos in (0, 1):
                g["sequence"].append(dict(**order(cell, inputs[2]), scene=scene, position=pos))
        groups.append(g)
    require(next(slots, None) is None)
    return dict(study=STUDY, model=SOURCE, seed=seed, parent=PARENT, schedule=groups,
                attempt_cap=ATTEMPT_CAP, max_body_bytes=BODY_BOUND)


def material(row, relay=None):
    job = dict(initial_right=row["initial"], target_right=row["target"],
               transfers=[[k, v] for k, v in sorted(row["routes"].items())])
    if relay is not None:
        job.update(selected=relay, current_right=flip(row["initial"], row["routes"][relay]))
    return job


def repairs(row, route):
    return flip(flip(row["initial"], route), row["target"])


def key(row):
    return tuple(row[name] for name in ("methods", "better", "entries", "changed"))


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
    for g in plan["schedule"]:
        base = dict(model=SOURCE, block=g["owner"])
        slots[g["write"]] = dict(**base, phase="acquisition", stage="write")
        for r in g["practice"] + g["sequence"]:
            phase = "evaluation" if "scene" in r else "acquisition"
            common = {k: v for k, v in r.items() if k not in ("slot", "follow", "routes", "initial", "target")}
            for key in ("slot", "follow"):
                if r[key]:
                    slots[r[key]] = dict(**base, **common, phase=phase, stage=key)
    require(sorted(slots) == [f"formal-{i:04}" for i in range(1, CAP+1)])
    return slots


def qualification(plan):
    slots = allowed_slots(plan)
    views = set()
    paths = states = blind = 0
    for g in plan["schedule"]:
        old = g["old"]
        menu = {key(r): r for r in g["sequence"][::2]}
        require(set(menu) == set(CELLS))
        previous = repairs(g["practice"][0], old)
        require(len(previous) == 2 and repairs(g["practice"][1], old) == previous)
        for r, other in zip(g["sequence"][::2], g["sequence"][1::2], strict=True):
            require(material(r) == material(other) and key(r) == key(other) and r["scene"] == other["scene"])
            n, k, e, change = key(r)
            ids = r["routes"]
            routes = list(ids.values())
            fixes = {a: repairs(r, a) for a in routes}
            require(len(ids) == e and len(fixes) == len(set(fixes.values())) == n)
            require(routes.count(old) == 1 and len(r["target"]) == 6 and len(r["initial"]) == 4)
            require(all(len(set(a)) == 6 and len(flip(old, a)) == 6 for a in fixes if a != old))
            require((fixes[old] == previous) is (not change))
            require(len(fixes[old]) == (6 if change else 2))
            require(sum(len(v) < len(fixes[old]) for v in fixes.values()) == (k if change else 0))
            if n > 1:
                charges = Counter(len(fixes[a]) for a in routes)
                require(charges == {2: 1, 4: 6, 6: 1, 8: e-8})
                require(ids == menu[n, k, e, not change]["routes"])
                if e == 20:
                    twin = menu[n, 8-k, e, change]["routes"]
                    require(sorted(Counter(routes).values()) == sorted(Counter(twin.values()).values()))
                if not change:
                    # No single first action wins in both goals, despite identical tariffs.
                    alt = menu[n, k, e, True]
                    require(all(len(fixes[a])+len(repairs(alt, a)) >= 8 for a in fixes))
                    blind += 1
            views.add(canonical(material(r)))
            paths += e
            states += n
    require(len(views) == PAIRS)
    return dict(study=STUDY, model_calls=0, heldout_pairs=PAIRS, old_jobs=2*WRITERS, possible_calls=len(slots),
                first_views=len(views), labeled_success_paths=paths, distinct_repair_states=states,
                open_goal_pairs_with_disjoint_optima=blind, blind_min_mean_excess_on_open_pairs=2)
