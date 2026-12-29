"""v68. Relocate one duplicate practice record, keeping both original facts."""
from collections import Counter
from copy import deepcopy
from itertools import product
import re

from research.build_reuse import canonical, digest
from .awm64_design import replica
from .awm64_memory import StudyRequest
from .awm64_trial import heldout
from .openness47_design import task
from .rollup_material_scope import MATERIALS, check_practice
from .rollup_scope_design import (ATTEMPTS, DECISIONS, MODEL, allocate as balanced,
                                  assignment as positions)
from .rollup_scope_pairs import PRICES
from .schedule_offers import require


DESIGN = "rollup-episode-placement-v68"
LAYOUTS = ("compact", "early", "near")
ORDER_KEYS = dict(zip(("neutral", "record", "method"), LAYOUTS, strict=True))
CELLS = tuple(product(PRICES, MATERIALS, LAYOUTS))


def allocate(seed):
    """Use the balanced three-position schedule with a fresh domain and no legend."""
    require(isinstance(seed, str) and re.fullmatch("[0-9a-f]{64}", seed) is not None)
    return balanced(digest(canonical([DESIGN, "presentation", seed])))


def assignment(blocks):
    for slot, owner, (price, position), material in positions(blocks):
        yield slot, owner, (price, ORDER_KEYS[position]), material


def _layout(common, material, duplicate, location):
    require(location in LAYOUTS)
    content = deepcopy(common)
    content["saved_experience"] = [{"material": deepcopy(material)}]
    if location == "early":
        content["historical_facts"].append(deepcopy(duplicate))
    if location == "near":
        content["saved_experience"].insert(0, deepcopy(duplicate))
    return content


def check_move(bodies, duplicate):
    """The only move on the wire is a whole object and a single list comma."""
    short, early, near = (bodies[l] for l in LAYOUTS)
    obj = canonical(canonical(duplicate).decode("utf8"))[1:-1]
    require(len(early) == len(near) == len(short) + len(obj) + 1 <= 32768)
    require(short.count(obj) == 0 and early.count(obj) == near.count(obj) == 1)
    require(early.replace(b"," + obj, b"") == short == near.replace(obj + b",", b""))
    require(early.index(obj) < near.index(obj) and Counter(early) == Counter(near))


def build_cells(group, history, price):
    """All three arms receive the very same selected practice copy, if any."""
    demo, = history["notes"]["awm_rule"]["workflows"]
    duplicate = {"copy_of_past_job": {k: demo[k] for k in ("observation", "outcome", "task")}}
    values = dict(facts=None, procedure=history["notes"]["procedure"], awm_rule=demo["actions"])
    item = dict(width=2, changed=PRICES[price], arm="facts", slot="offline")
    request, _ = heldout(group, history, item, MODEL)
    base = request.content
    require("saved_experience" not in base and len(base["historical_facts"]) == 2)
    require(any(f["job"] == demo["observation"] and f["accepted"] and
                f["cost"] == demo["outcome"]["cost"] for f in base["historical_facts"]))
    require(list(sorted(base)) == ["historical_facts", "job", "operation", "rules"])
    cells = {}
    for arm, material in values.items():
        bodies = {}
        for tag in LAYOUTS:
            content = _layout(base, material, duplicate, tag)
            bodies[tag] = StudyRequest("offline", MODEL, content).wire_bytes()
            cells[arm, tag] = content
        check_move(bodies, duplicate)
    return cells


def freeze(groups, histories, seed, committed_histories):
    require(len(groups) == len(histories) == 32 and digest(canonical(histories)) == committed_histories)
    roster = {}
    for group, history in zip(groups, histories, strict=True):
        key = group["owner"]
        require(type(key) is int and 1 <= key <= 32 and key == history["owner"] and key not in roster)
        check_practice(group, history)
        roster[key] = group, history
    cells = {}
    for owner, original in enumerate(replica()["schedule"], 1):
        group, history = roster[owner]
        for price, changed in PRICES.items():
            item = dict(width=2, changed=changed)
            require(canonical(task(group, item=item)) == canonical(task(original, item=item)))
            cells[owner, price] = build_cells(group, history, price)
    blocks = allocate(seed)
    requests, rows = [], []
    for slot, owner, cell, arm in assignment(blocks):
        price, layout = cell
        req = StudyRequest(slot, MODEL, cells[owner, price][arm, layout])
        requests.append(req)
        rows.append([slot, owner, list(cell), arm, req.sha256, req.payload_sha256])
    require(len({r.payload_sha256 for r in requests}) == len(requests) == DECISIONS)
    packet = dict(design=DESIGN, model=MODEL, count=DECISIONS, max_attempts=ATTEMPTS,
                  histories=committed_histories, schedule=digest(canonical(blocks)),
                  inputs=digest(canonical(rows)))
    return packet, requests
