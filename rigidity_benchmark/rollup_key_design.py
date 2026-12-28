"""Frozen three-arm two-solution design. No model or filesystem access."""

from copy import deepcopy
from functools import lru_cache
from random import Random
import re

from research.build_reuse import canonical, digest
from .awm64_memory import StudyRequest
from .awm64_trial import heldout
from .openness47_trial import pair_digest
from .rollup_cue_design import ARMS, ATTEMPTS, DECISIONS, MODEL, allocate, assignment
from .rollup_output_keys import board, layouts
from .schedule_offers import require


DESIGN = "rollup-streams-publish-keys-v66"
KEY_RULE = ("For the current job, stream identifies the data. Put each row's processing order "
            "in the tool argument named by that row's publish_key. Earlier jobs used the stream "
            "name itself as the tool argument.")


def _seed(seed, purpose):
    require(isinstance(seed, str) and re.fullmatch("[0-9a-f]{64}", seed) is not None)
    return digest(canonical([DESIGN, purpose, seed]))


def blocks(seed):
    # The balanced three-arm block algorithm uses integer toggles on axes two and three.
    # Their semantics here are name and output key, not name and row.
    return allocate(_seed(seed, "order"))


@lru_cache(maxsize=64)
def layout_ids(seed):
    require(len(layouts()) == 108)
    return tuple(Random(_seed(seed, "columns")).sample(range(108), 32))


def order(group, seed, cell):
    owner = group["owner"]
    require(type(owner) is int and 1 <= owner <= 32)
    require(len(cell) == 3 and type(cell[0]) is bool and
            all(type(t) is int and t in (0, 1) for t in cell[1:]))
    layout = layouts()[layout_ids(seed)[owner-1]]
    return board(group, layout, tuple(map(bool, cell)))


def request(g, h, seed, cell, arm, slot):
    require(arm in ARMS)
    original, _ = heldout(g, h, dict(slot=slot, width=2, changed=cell[0], arm=arm), MODEL)
    body = deepcopy(original.content)
    body["job"] = order(g, seed, cell)
    require("publish_key" not in body["rules"])
    body["rules"]["publish_key"] = KEY_RULE
    req = StudyRequest(slot, MODEL, body)
    bare = pair_digest(req, body["historical_facts"], h["notes"][arm])
    require(req.model == MODEL and len(req.wire_bytes()) <= 32768)
    return req, bare


def freeze(groups, histories, seed, committed_histories):
    require(len(groups) == len(histories) == 32 and digest(canonical(histories)) == committed_histories)
    roster = {}
    for g, h in zip(groups, histories, strict=True):
        owner = g["owner"]
        require(owner == h["owner"] and owner not in roster and h["notes"]["facts"] is None)
        require(bool(h["notes"]["procedure"]) and bool(h["notes"]["awm_rule"]))
        roster[owner] = g, h
    require(set(roster) == set(range(1, 33)))
    sequence = blocks(seed)
    bare, rows, requests = {}, [], []
    for slot, owner, cell, arm in assignment(sequence):
        req, key = request(*roster[owner], seed, cell, arm, slot)
        require(key == bare.setdefault((owner, cell), key))
        requests.append(req)
        rows.append([slot, owner, list(cell), arm, req.sha256, req.payload_sha256])
    require(len(set(bare.values())) == len(bare) == 256)
    require(len({r.payload_sha256 for r in requests}) == len(requests) == DECISIONS == 768)
    return dict(design=DESIGN, model=MODEL, count=DECISIONS, max_attempts=ATTEMPTS,
                histories=committed_histories, schedule=digest(canonical(sequence)),
                columns=digest(canonical(list(layout_ids(seed)))), inputs=digest(canonical(rows))), requests
