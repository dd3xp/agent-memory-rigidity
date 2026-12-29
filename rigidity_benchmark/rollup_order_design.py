"""New two-solution practices and counterbalanced episode order (v69). No I/O."""

from collections import Counter
from copy import deepcopy
from itertools import permutations, product
import json
from random import Random
import re

from research.build_reuse import canonical, digest
from . import openness47_design as env
from .awm64_memory import StudyRequest
from .rollup_binding_holdout import _jobs, availability
from .rollup_context_design import MODEL, PRICES, build_cells
from .schedule_offers import require


STUDY = "rollup-practice-order-v69"
HISTORIES = 36
ACQUISITION = 3 * HISTORIES
EVALUATION = 12 * HISTORIES
SLOTS = ACQUISITION + EVALUATION
RETRIES = 54
ATTEMPTS = SLOTS + RETRIES
CONTROLS = ("facts", "awm_rule")
BLOCKS = tuple(product(PRICES, ("procedure", "control")))
POSITIONS = ("early", "near", "after")


def _people(rng):
    # Four complete cycles per stratum plus complementary half cycles.
    # Each visit has exactly nine owners per price x role.
    pattern = (0, 1, 3, 2)
    base = rng.sample(BLOCKS, 4)
    offsets = rng.sample(range(4), 4)
    people = []
    for j, control in enumerate(CONTROLS):
        picks = rng.sample([0, 1] * 9, 18)
        for shift in list(range(4)) * 4 + offsets[2*j:2*j+2]:
            visits = [base[(v + shift) % 4] for v in pattern]
            names, view = ("".join(rng.sample(env.NAMES, 7)) for _ in range(2))
            people.append(dict(names=names, view=view, control=control, pick=picks.pop(),
                               visits=visits))
    rng.shuffle(people)
    return people


def candidate(seed, *, synthetic):
    """Rebuild the complete roster using only a caller-supplied seed."""
    require(type(synthetic) is bool and isinstance(seed, str) and re.fullmatch("[a-f0-9]{64}", seed))

    def rng(key):
        return Random(digest(canonical([STUDY, "fixture" if synthetic else "study", key, seed])))

    slots = iter(f"formal-{i:04}" for i in range(1, SLOTS + 1))
    groups = []
    samples = zip(_people(rng("roles")), _jobs(rng("geometry"), HISTORIES), strict=True)
    for owner, (person, config) in enumerate(samples, 1):
        g = dict(**person, **config, owner=owner, practice=[next(slots), next(slots)],
                 writing={"procedure": next(slots)})
        env.qualify_geometry(g)
        groups.append(g)
    between, within = rng("visits"), rng("order")
    orders = {k: within.sample(list(permutations(POSITIONS)) * 3, 18)
              for k in product(CONTROLS, BLOCKS)}
    sequence = []
    for visit in range(4):
        for g in between.sample(groups, HISTORIES):
            block = g["visits"][visit]
            price, role = block
            arm = g["control"] if role == "control" else role
            for place in orders[g["control"], block].pop():
                sequence.append(dict(slot=next(slots), owner=g["owner"], cell=[price, arm, place]))
    require(not any(orders.values()) and next(slots, None) is None)
    return json.loads(canonical(dict(study=STUDY, synthetic=synthetic, groups=groups, sequence=sequence)))


def validate(plan, seed, *, synthetic):
    require(canonical(plan) == canonical(candidate(seed, synthetic=synthetic)))


def _native_array(contents):
    return canonical(canonical(contents["saved_experience"]).decode("utf8"))[1:-1]


def check_reverse(near, after):
    """The only wire edit is the exchange of the two whole memory entries."""
    left, right = [x["saved_experience"] for x in (near, after)]
    require(len(left) == 2 and set(left[0]) == {"copy_of_past_job"} and set(left[1]) == {"material"})
    require(canonical(left[::-1]) == canonical(right))
    a, b = [StudyRequest("offline", MODEL, x).wire_bytes() for x in (near, after)]
    old, new = map(_native_array, (near, after))
    require(a.count(old) == b.count(new) == 1 and a.replace(old, new) == b)
    require(Counter(a) == Counter(b) and a != b and len(b) <= 32768)


def eligibility(group, history):
    # No matching on wording, explicit names, previous decisions or number of edits.
    provenance = availability(group, history)
    return dict(written=provenance["written"], successes=provenance["successes"],
                eligible=bool(provenance["successes"] and provenance["written"]))


def _cells(group, history):
    out = {}
    for price in PRICES:
        # Verifies the same single move across the current order as in v68.
        cells = build_cells(group, history, price)
        for arm in ("procedure", group["control"]):
            early, near = cells[arm, "early"], cells[arm, "near"]
            after = deepcopy(near)
            after["saved_experience"].reverse()
            check_reverse(near, after)
            out[price, arm, "early"] = early
            out[price, arm, "near"] = near
            out[price, arm, "after"] = after
    return out


def materialize(plan, seed, histories, *, synthetic):
    """Freeze all eligible tests before the first evaluation. Preserve gaps."""
    validate(plan, seed, synthetic=synthetic)
    status, cells = {}, {}
    for g, h in zip(plan["groups"], histories, strict=True):
        k = g["owner"]
        status[k] = eligibility(g, h)
        cells[k] = _cells(g, h) if status[k]["eligible"] else {}
    withheld, jobs, payloads = [], [], set()
    for position in plan["sequence"]:
        owner, slot = position["owner"], position["slot"]
        price, arm, place = position["cell"]
        if not status[owner]["eligible"]:
            withheld.append(slot)
            continue
        req = StudyRequest(slot, MODEL, cells[owner].pop((price, arm, place)))
        require(req.payload_sha256 not in payloads and len(req.wire_bytes()) <= 32768)
        payloads.add(req.payload_sha256)
        jobs.append((req, owner, (price, place), arm))
    require(not any(cells.values()) and len(jobs) + len(withheld) == EVALUATION)
    return status, jobs, withheld
