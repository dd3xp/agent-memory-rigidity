"""Build the v67 assignments, never sending or persisting a request."""

from collections import Counter
from itertools import product
from random import Random
import re

from research.build_reuse import canonical, digest
from .awm64_design import replica
from .awm64_memory import StudyRequest
from .awm64_trial import heldout
from .openness47_design import task
from .rollup_cue_design import MODEL
from .rollup_material_scope import LABELS, MATERIALS, ORDERS, extra_pairs, packet
from .rollup_scope_pairs import PRICES
from .schedule_offers import require


DESIGN = "rollup-material-category-v67"
DECISIONS = 576
ATTEMPTS = 630
BLOCKS = tuple(product(PRICES, MATERIALS))


def _rng(seed, purpose):
    require(isinstance(seed, str) and re.fullmatch("[0-9a-f]{64}", seed) is not None)
    return Random(digest(canonical([DESIGN, purpose, seed])))


def legends(seed):
    rng = _rng(seed, "legend")
    deck = list(ORDERS * 5 + rng.choice(extra_pairs()))
    rng.shuffle(deck)
    return tuple(deck)


def allocate(seed):
    """Visit every history once per round and every price/material once per history."""
    rng = _rng(seed, "presentation")
    owners = rng.sample(range(1, 33), 32)
    offsets = rng.sample(range(6), 6)
    combos = rng.sample(BLOCKS, 6)
    decks = {}
    for key in combos:
        pool = list(ORDERS * 5 + rng.choice(extra_pairs()))
        rng.shuffle(pool)
        decks[key] = pool
    blocks = []
    for offset in offsets:
        visit = []
        for i, owner in enumerate(owners):
            combo = combos[(i + offset) % 6]
            visit.append((owner, *combo, decks[combo].pop()))
        rng.shuffle(visit)
        blocks.extend(visit)
    require(not any(decks.values()))
    return tuple(blocks)


def assignment(blocks):
    require(len(blocks) == 192)
    for start in range(0, 192, 32):
        visit = blocks[start:start+32]
        require({row[0] for row in visit} == set(range(1, 33)))
        counts = Counter((p, a) for _, p, a, _ in visit)
        require(set(counts) == set(BLOCKS) and sorted(counts.values()) == [5]*4 + [6]*2)
    require(len({row[:3] for row in blocks}) == 192)
    for price, arm in BLOCKS:
        counts = Counter(t for _, p, a, t in blocks if (p, a) == (price, arm))
        require(set(counts) == set(ORDERS) and sorted(counts.values()) == [5]*4 + [6]*2)
    for index, (owner, price, arm, order) in enumerate(blocks):
        for j, label in enumerate(order, 1):
            yield f"formal-{index*3+j:04}", owner, (price, label), arm


def freeze(groups, histories, seed, committed_histories):
    require(len(groups) == len(histories) == 32 and digest(canonical(histories)) == committed_histories)
    books, blocks = legends(seed), allocate(seed)
    roster = {}
    for group, history in zip(groups, histories, strict=True):
        owner = group["owner"]
        require(type(owner) is int and 1 <= owner <= 32 and owner == history["owner"] and owner not in roster)
        roster[owner] = group, history
    expected = {}
    for owner, original in enumerate(replica()["schedule"], 1):
        g, h = roster[owner]
        for price, changed in PRICES.items():
            item = dict(width=2, changed=changed)
            require(canonical(task(g, item=item)) == canonical(task(original, item=item)))
            expected[owner, price] = packet(g, h, changed, books[owner-1])
    bare, rows, requests = {}, [], []
    for slot, owner, cell, arm in assignment(blocks):
        price, label = cell
        book = books[owner-1]
        legend = {str(i): LABELS[role] for i, role in enumerate(book, 1)}
        item = dict(width=2, changed=PRICES[price], slot=slot, arm=arm)
        old, base = heldout(*roster[owner], item, MODEL)
        require(base == bare.setdefault((owner, price), base))
        body = dict(old.content, category_key=legend, historical_material_category=book.index(label)+1)
        req = StudyRequest(slot, MODEL, body)
        require(req.wire_bytes() == expected[owner, price][arm][label])
        requests.append(req)
        rows.append([slot, owner, list(cell), arm, req.sha256, req.payload_sha256])
    require(len(set(bare.values())) == len(bare) == 64)
    require(len({r.payload_sha256 for r in requests}) == len(requests) == DECISIONS)
    summary = dict(design=DESIGN, model=MODEL, count=DECISIONS, max_attempts=ATTEMPTS,
                   histories=committed_histories, schedule=digest(canonical(blocks)),
                   legends=digest(canonical(books)), inputs=digest(canonical(rows)))
    return summary, requests
