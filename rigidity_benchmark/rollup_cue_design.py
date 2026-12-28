"""Offline allocation for the crossed two-solution cue experiment.

The custodian supplies all authenticated v64 main35 histories and the prespecified
randomization seed. This module never dispatches or saves any model inputs.
"""

from collections import Counter
from itertools import permutations
from random import Random
import re

from research.build_reuse import canonical, digest
from .awm64_design import MODELS
from .awm64_memory import StudyRequest
from .awm64_trial import heldout
from .openness47_trial import pair_digest
from .rollup_cues import CELLS
from .rollup_relabel import presentation
from .schedule_offers import require


ARMS = ("facts", "procedure", "awm_rule")
MODEL = MODELS["main35"]
ORDERS = tuple(permutations(ARMS))
DESIGN = "rollup-names-positions-prices-v65"
DECISIONS = 768
ATTEMPTS = 840


def allocate(seed):
    """Each of eight rounds visits each history once and every factorial cell four times."""
    require(isinstance(seed, str) and re.fullmatch("[0-9a-f]{64}", seed) is not None)
    rng = Random(f"{DESIGN}/{seed}")
    histories = rng.sample(range(1, 33), 32)
    shifts = rng.sample(range(8), 8)
    cells = rng.sample(CELLS, 8)
    orders = {}
    for cell in cells:
        pool = list(ORDERS) * 5 + rng.sample(ORDERS, 2)
        rng.shuffle(pool)
        orders[cell] = pool
    blocks = []
    for turn, shift in enumerate(shifts, 1):
        for i in rng.sample(range(32), 32):
            cell = cells[(i+shift) % 8]
            blocks.append(dict(turn=turn, owner=histories[i], cell=list(cell),
                               order=list(orders[cell].pop())))
    qualify(blocks)
    return blocks


def qualify(blocks):
    require(len(blocks) == 256)
    owners = set(range(1, 33))
    cells = {canonical(list(c)) for c in CELLS}
    seen, orders = set(), {cell: Counter() for cell in cells}
    for i, row in enumerate(blocks):
        cell = canonical(row["cell"])
        order = tuple(row["order"])
        owner = row["owner"]
        require(type(owner) is int and owner in owners and row["turn"] == i//32+1
                and cell in cells and order in ORDERS)
        require((owner, cell) not in seen)
        seen.add((owner, cell))
        orders[cell][order] += 1
    for offset in range(0, 256, 32):
        group = blocks[offset:offset+32]
        require({b["owner"] for b in group} == owners)
        require(Counter(canonical(b["cell"]) for b in group) == {cell: 4 for cell in cells})
    require(all(sorted(n.values()) == [5, 5, 5, 5, 6, 6] for n in orders.values()))


def assignment(blocks):
    qualify(blocks)
    for i, row in enumerate(blocks):
        for j, arm in enumerate(row["order"]):
            yield f"formal-{3*i+j+1:04}", row["owner"], tuple(row["cell"]), arm


def _request(group, history, cell, arm, slot):
    changed, rename, reorder = cell
    item = dict(slot=slot, width=2, changed=changed, arm=arm)
    original, _ = heldout(group, history, item, MODEL)
    data = original.content.copy()
    data["job"] = presentation(group, data["job"], rename, reorder)
    req = StudyRequest(slot, MODEL, data)
    bare = pair_digest(req, data["historical_facts"], history["notes"][arm])
    require(req.model == MODEL and len(req.wire_bytes()) <= 32768)
    if not rename and not reorder:
        require(original.wire_bytes() == req.wire_bytes())
    return req, bare


def freeze(groups, histories, seed, committed_histories):
    """Build all new inputs at once. A missing arm or a duplicate stops the whole design."""
    require(len(groups) == len(histories) == 32 and digest(canonical(histories)) == committed_histories)
    by_owner = {}
    for g, h in zip(groups, histories, strict=True):
        owner = g["owner"]
        require(owner == h["owner"] and owner not in by_owner and h["notes"]["facts"] is None)
        require(bool(h["notes"]["procedure"]) and bool(h["notes"]["awm_rule"]))
        by_owner[owner] = g, h
    require(set(by_owner) == set(range(1, 33)))
    blocks = allocate(seed)
    bare, rows, requests = {}, [], []
    for slot, owner, cell, arm in assignment(blocks):
        req, key = _request(*by_owner[owner], cell, arm, slot)
        require(key == bare.setdefault((owner, cell), key))
        requests.append(req)
        rows.append([slot, owner, list(cell), arm, req.sha256, req.payload_sha256])
    require(len(set(bare.values())) == len(bare) == 256)
    require(len({r.payload_sha256 for r in requests}) == len(requests) == DECISIONS)
    return dict(design=DESIGN, model=MODEL, count=DECISIONS, max_attempts=ATTEMPTS,
                histories=committed_histories, schedule=digest(canonical(blocks)),
                inputs=digest(canonical(rows))), requests
