"""Cross method count with the number of cheaper methods on balanced physical states."""

from collections import Counter
from itertools import combinations, product
from random import Random
from secrets import randbelow

from research.build_reuse import canonical
from .relay57_design import ARMS, BINS, BODY_BOUND, SOURCE, flip, key, material, repairs, text
from .schedule_offers import require


STUDY = "release-v58-relay-balanced"
PARENT = "c378c4f5653380d55f8a1b545b7a39c0f6022979"
BLOCKS = 2
WRITERS = BLOCKS * 2
METHODS, BETTER, LABELS = (16, 40), (1, 8), 47
MENUS = tuple(product(METHODS, BETTER, [LABELS])) + ((1, 0, 1),)
CELLS = tuple((*menu, flag) for menu in MENUS for flag in (False, True))
PAIRS = WRITERS * len(CELLS)
# Each writer has two two-step practice jobs and one note. Assigned cells
# begin at the already reached state and require a single correction.
CAP = WRITERS * (5 + sum(2 if e == 1 else 4 for _, _, e, _ in CELLS))
ATTEMPT_CAP = 174


def options(old, origin, practiced, alternate):
    """Enumerate transfers of six boxes around a four-box incumbent correction."""
    cheap, other = [], []
    mid = flip(origin, old)
    for move in map(text, combinations(BINS, 6)):
        delta = flip(old, move)
        if len(delta) != 6 or len(flip(mid, delta)) != 6 or len(flip(delta, practiced)) != 6:
            continue
        cost = len(flip(delta, alternate))
        if cost == 2:
            cheap.append(move)
        if cost == 6:
            other.append(move)
    require((len(cheap), len(other)) == (9, 54))
    return cheap, other


def menus(rng, labels, old, cheap, other):
    rng.shuffle(cheap)
    rng.shuffle(other)
    result = {(1, 0, 1): {labels[0]: old}}
    for n, k in product(METHODS, BETTER):
        # Rows have fixed roles even after shuffling their physical positions.
        # Exchange the eight-fold repetition with eight distinct alternatives.
        low = cheap[:8] if k == 8 else [cheap[0]] * 8
        high = [other[0]] * 8 if k == 8 else other[:8]
        fillers = [other[8 + (i if n == 40 else i % 6)] for i in range(30)]
        result[n, k, LABELS] = dict(zip(labels, [old] + low + high + fillers, strict=True))
    return result


def block(rng):
    alphabet = list(BINS)
    rng.shuffle(alphabet)

    def codes(*positions):
        return text(alphabet[i] for i in positions)

    old, origin = codes(*range(6)), codes(0, 1, 6, 7)
    fixes = [codes(1, 5, 7, 11), codes(0, 5, 6, 11)]
    rng.shuffle(fixes)
    cheap, other = options(old, origin, *fixes)
    labels = [f"R{i:02d}" for i in rng.sample(range(10, 100), LABELS)]
    table = menus(rng, labels, old, cheap, other)
    # The involution exchanges the two corrections, fixes the incumbent and
    # its final location, and preserves all relay IDs for the second history.
    mirror = str.maketrans(codes(0) + codes(1) + codes(6) + codes(7),
                           codes(1) + codes(0) + codes(7) + codes(6))
    twin = {m: {i: text(t.translate(mirror)) for i, t in rows.items()} for m, rows in table.items()}
    choices = [s for s in map(text, combinations(BINS, 4))
               if s != origin and text(s.translate(mirror)) == s and len(flip(s, old)) == 6
               and all(len(flip(flip(s, old), f)) == 6 for f in fixes)]
    return old, origin, rng.sample(choices, 2), [(fixes, table), (fixes[::-1], twin)]


def build(seed):
    require(type(seed) is str and len(seed) == 64 and set(seed) <= set("0123456789abcdef"))
    slots = iter(f"formal-{i:04}" for i in range(1, CAP + 1))
    groups, scene = [], 0
    for b in range(BLOCKS):
        rng = Random(f"balanced-relays-{seed}-{b}")
        old, origin, starts, twins = block(rng)
        for fixes, table in twins:
            def order(cell, start, assigned=False):
                n, k, e, changed = cell
                return dict(slot=next(slots), follow=None if assigned else next(slots),
                            assigned=assigned, methods=n, better=k, entries=e, changed=changed,
                            initial=start, target=flip(flip(start, old), fixes[int(changed)]),
                            routes=table[n, k, e])

            practice = [order((1, 0, 1, False), start) for start in starts]
            group = dict(owner=len(groups) + 1, block=b + 1, old=old, practice=practice,
                         write=next(slots), sequence=[])
            for cell in rng.sample(CELLS, len(CELLS)):
                scene += 1
                for pos in (0, 1):
                    row = order(cell, origin, cell[2] == 1)
                    group["sequence"].append(dict(**row, scene=scene, position=pos))
            groups.append(group)
    require(next(slots, None) is None)
    return dict(study=STUDY, model=SOURCE, seed=seed, parent=PARENT, schedule=groups,
                attempt_cap=ATTEMPT_CAP, max_body_bytes=BODY_BOUND)


def lottery():
    return [randbelow(2) for _ in range(PAIRS)]


def assign(plan, allocation):
    require(type(allocation) is list and len(allocation) == PAIRS
            and all(type(i) is int and i in (0, 1) for i in allocation))
    return {r["slot"]: ARMS[allocation[r["scene"] - 1] ^ r["position"]]
            for g in plan["schedule"] for r in g["sequence"]}


def allowed_slots(plan):
    require(canonical(build(plan["seed"])) == canonical(plan))
    slots = {}
    for g in plan["schedule"]:
        base = dict(model=SOURCE, block=g["owner"])
        slots[g["write"]] = dict(**base, phase="acquisition", stage="write")
        for r in g["practice"] + g["sequence"]:
            common = {k: v for k, v in r.items() if k not in ("slot", "follow", "routes", "initial", "target")}
            for k in ("slot", "follow"):
                if r[k]:
                    slots[r[k]] = dict(**base, **common, phase="evaluation" if "scene" in r else "acquisition",
                                       stage="assigned" if r["assigned"] else k)
    require(sorted(slots) == [f"formal-{i:04}" for i in range(1, CAP + 1)])
    return slots


def qualification(plan):
    slots = allowed_slots(plan)
    open_views, assigned_views = set(), Counter()
    paths = states = 0
    for g in plan["schedule"]:
        old = g["old"]
        menu = {key(r): r for r in g["sequence"][::2]}
        require(set(menu) == set(CELLS))
        trained = {repairs(r, old) for r in g["practice"]}
        require(len(trained) == 1 and len(next(iter(trained))) == 4)
        practice_menu = g["practice"][0]["routes"]
        require(list(practice_menu.values()) == [old] and g["practice"][1]["routes"] == practice_menu)
        prior = next(iter(trained))
        profiles = {}
        for r, peer in zip(g["sequence"][::2], g["sequence"][1::2], strict=True):
            n, k, e, change = key(r)
            routes = r["routes"]
            require(r["scene"] == peer["scene"] and key(peer) == key(r) and material(peer) == material(r))
            require(len(r["target"]) == 6 and len(r["initial"]) == 4 and len(routes) == e)
            require(len(set(routes.values())) == n and set(routes.items()) >= set(practice_menu.items()))
            require(list(routes.values()).count(old) == 1 and routes == menu[n, k, e, not change]["routes"])
            fixes = {v: repairs(r, v) for v in routes.values()}
            require(len(set(fixes.values())) == n and len(fixes[old]) == 4)
            require(len(set(fixes[old]) & set(prior)) == (2 if change else 4))
            require(sum(len(f) < 4 for f in fixes.values()) == (k if change else 0))
            for v, f in fixes.items():
                mid = flip(r["initial"], v)
                require(len(mid) == 6 and len(v) == 6 and len(set(f) & set(mid)) * 2 == len(f))
                require(v == old or len(flip(v, old)) == 6)
            if r["assigned"]:
                require(e == 1 and r["follow"] is None)
                assigned_views[canonical(material(r, next(iter(routes))))] += 1
                continue
            require(e == LABELS and r["follow"])
            profile = [len(fixes[v]) for _, v in sorted(routes.items())]
            require(Counter(profile) == ({4: 1, 6: 38, 2: 8} if change else {4: 1, 6: 46}))
            require(profiles.setdefault(change, profile) == profile)
            twin = menu[n, 9-k, e, change]["routes"]
            require(sorted(Counter(routes.values()).values()) == sorted(Counter(twin.values()).values()))
            open_views.add(canonical(material(r)))
            paths += e
            states += n
    require(len(open_views) == 32 and len(assigned_views) == 4 and set(assigned_views.values()) == {2})
    return dict(study=STUDY, model_calls=0, heldout_pairs=PAIRS, old_jobs=WRITERS*2,
                first_views=len(open_views), assigned_pairs=8, distinct_assigned_jobs=len(assigned_views),
                possible_calls=len(slots), open_labeled_paths=paths, open_repair_states=states,
                candidate_transfers_per_history=dict(cheaper=9, other=54),
                practice_overlap_per_menu=1, old_correction_size=4, assigned_direct_corrections=True)
