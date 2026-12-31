"""One paired test of historical receipt placement using newly acquired workflows.

No model I/O. The exclusion roster contains only hashes of sorted amount vectors.
Sample test vectors without replacement. Targets and volume patterns may recur.
"""
from collections import Counter
from itertools import permutations, product
from random import Random
import re
import json

from research.build_reuse import canonical, digest
from . import openness47_design as scene
from .awm64_memory import StudyRequest
from .rollup_context_design import MODEL, PRICES, build_cells
from .rollup_order_design import eligibility
from .schedule_offers import require

STUDY = "placement-v75"
N = 256
ARMS = ("facts", "procedure")
POSITIONS = ("early", "near")
CELLS = tuple(product(PRICES, ARMS, POSITIONS))
ACQUISITION = N * 3
LOGICAL = ACQUISITION + N * len(CELLS)
PHYSICAL = LOGICAL + 256
PATTERN = (0, 1, 7, 2, 6, 3, 5, 4)


def fingerprint(values):
    return digest(canonical(sorted(values)))


def exclusions(groups):
    return sorted({fingerprint(row) for g in groups for row in (g["amounts"], *g["old"])})


def choices(excluded):
    return [[a]*5 + [b]*2 for a, b in permutations(range(11, 40), 2)
            if a not in (2*b, 3*b) and b not in (2*a, 3*a)
            and fingerprint([a]*5 + [b]*2) not in excluded]


def _orders(rng):
    # Each consecutive block of eight histories has all cells at each ordinal
    # and all off-diagonal ordered adjacent pairs exactly once.
    for _ in range(N // 8):
        labels = rng.sample(CELLS, 8)
        for start in rng.sample(range(8), 8):
            yield [list(labels[(start + v) % 8]) for v in PATTERN]


def candidate(seed, excluded, *, synthetic):
    require(MODEL == "gemini-3.5-flash-lite" and PRICES == {"stable": False, "changed": True})
    require(type(synthetic) is bool and re.fullmatch("[0-9a-f]{64}", seed))
    require(excluded == sorted(set(excluded)) and all(re.fullmatch("[0-9a-f]{64}", h) for h in excluded))

    def rng(name):
        return Random(digest(canonical([STUDY, "mock" if synthetic else "sealed", seed, name])))

    taken = set(excluded)
    pool = choices(taken)
    require(len(pool) >= N)
    test = rng("amounts").sample(pool, N)
    old_rng, vol_rng, role_rng = map(rng, ("practice", "volume", "names"))
    picks = rng("receipt").sample([0, 1] * (N // 2), N)
    groups = []
    for i, (amounts, pick, order) in enumerate(zip(test, picks, _orders(rng("order")), strict=True), 1):
        for _ in range(512):
            old = scene.old_jobs(old_rng)
            keys = {fingerprint(v) for v in old}
            if len(keys) == 2 and taken.isdisjoint(keys):
                taken.update(keys)
                break
        else:
            raise ValueError("No fresh practice pair")
        names, view = ("".join(role_rng.sample(scene.NAMES, 7)) for _ in range(2))
        # Only the practice profile and the two-solution volume column are ever used.
        a, b, *_ = scene.volumes(vol_rng)
        groups.append(dict(
            owner=i, names=names, view=view, amounts=amounts, volumes=[a, b], pick=pick, old=old,
            jitter=[[s, -s, 0, 0, 0, 0, 0] for s in (-1, 1)],
            practice=[f"formal-{3*i-2:04}", f"formal-{3*i-1:04}"],
            writing={"procedure": f"formal-{3*i:04}"},
            sequence=[dict(slot=f"formal-{ACQUISITION+8*(i-1)+j:04}", cell=cell)
                      for j, cell in enumerate(order, 1)]))
    plan = dict(study=STUDY, model=MODEL, synthetic=synthetic, groups=groups,
                pool=len(pool), excluded=digest(canonical(excluded)))
    return json.loads(canonical(plan))


def slots(plan):
    found = {}
    for g in plan["groups"]:
        for phase, ids in (("practice", g["practice"]), ("write", g["writing"].values()),
                           ("test", [c["slot"] for c in g["sequence"]])):
            for name in ids:
                require(name not in found)
                found[name] = dict(model=MODEL, phase=phase, owner=g["owner"])
    require(set(found) == {f"formal-{i:04}" for i in range(1, LOGICAL+1)})
    require(len(plan["groups"]) == N and all(g["owner"] == i for i, g in enumerate(plan["groups"], 1)))
    return found


def qualify(plan, seed, excluded, *, synthetic):
    require(canonical(plan) == canonical(candidate(seed, excluded, synthetic=synthetic)))
    groups = plan["groups"]
    fresh = exclusions(groups)
    require(len(fresh) == 3*N and set(fresh).isdisjoint(excluded))
    slots(plan)
    for g in groups:
        require(set(g["names"]) == set(g["view"]) == set("ABCDEFG"))
        a, b = (scene.display(value, g["names"]) for value in (scene.A, scene.B))
        for j in range(2):
            require(scene.feasible(scene.task(g, old=j)) == {a: 22})
        for changed in PRICES.values():
            job = scene.task(g, item=dict(width=2, changed=changed))
            require(scene.feasible(job) == {a: 34 if changed else 22, b: 22 if changed else 34})
    for i in range(0, N, 8):
        order = [[tuple(r["cell"]) for r in g["sequence"]] for g in groups[i:i+8]]
        require(all(set(row) == set(CELLS) for row in order))
        require(all(set(col) == set(CELLS) for col in zip(*order, strict=True)))
        require(Counter(pair for row in order for pair in zip(row, row[1:])) == Counter(permutations(CELLS, 2)))
    return digest(canonical(plan))


def freeze(plan, histories):
    """Freeze only complete octets. An ineligible history leaves eight fixed holes."""
    withheld, roster, requests, bodies = [], [], [], set()
    for g, h in zip(plan["groups"], histories, strict=True):
        info = eligibility(g, h)
        roster.append(info)
        if not info["eligible"]:
            withheld.extend(item["slot"] for item in g["sequence"])
            continue
        staged = {p: build_cells(g, h, p) for p in PRICES}
        for item in g["sequence"]:
            price, arm, position = item["cell"]
            body = staged[price][arm, position]
            material, = [part["material"] for part in body["saved_experience"] if "material" in part]
            require(material == h["notes"][arm])
            req = StudyRequest(item["slot"], MODEL, body)
            require(req.payload_sha256 not in bodies and len(req.wire_bytes()) <= 32768)
            bodies.add(req.payload_sha256)
            requests.append((g["owner"], item["cell"], req))
    require(len(requests) + len(withheld) == N*8)
    return dict(histories=digest(canonical(histories)), availability=roster, withheld=withheld,
                requests={req.slot: req.sha256 for _, _, req in requests}), requests
