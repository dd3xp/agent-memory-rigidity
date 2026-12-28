"""Design check only. Two true practice solutions can compete on one unchanged job.

Construct the compatibility graph from public practice geometry, never held-out
responses. All illustrative layouts are deterministic witnesses, not a draw.
"""

from collections import Counter
from itertools import combinations, permutations, product

from . import openness47_design as h
from .awm64_design import MODELS, replica
from .awm64_memory import StudyRequest
from .awm64_trial import heldout
from .openness47_score import verify
from .price44_request import submit
from .rollup43_request import parse
from .schedule_offers import require


MATERIALS = ("facts", "procedure", "awm_rule")


def selected(group):
    return frozenset(s for s, bit in zip(group["names"], h.A, strict=True) if bit == "1")


def positions(view, keep):
    return {i for i, s in enumerate(view) if s in keep}


def prior_rows(group):
    return positions(group["view"], selected(group))


def edges(groups, balance=True):
    """Disjoint three-stream solutions. Exclude coincident and disjoint old row sets."""
    require(len(groups) == len({g["owner"] for g in groups}) == 32)
    for i, j in combinations(range(len(groups)), 2):
        a, b = groups[i], groups[j]
        if selected(a) & selected(b):
            continue
        if not balance or len(prior_rows(a) & prior_rows(b)) in (1, 2):
            yield i, j


def covers(links):
    """Enumerate perfect matchings once, with no model outcomes or ranking."""
    neighbors = [set() for _ in range(32)]
    for i, j in links:
        require(0 <= i < j < 32)
        neighbors[i].add(j)
        neighbors[j].add(i)

    def visit(left):
        if not left:
            yield ()
            return
        i = min(left, key=lambda k: (len(neighbors[k] & left), k))
        for j in sorted(neighbors[i] & left):
            pair = min(i, j), max(i, j)
            for rest in visit(left - {i, j}):
                yield (pair,) + rest

    yield from visit(set(range(32)))


def views(a, b):
    """Both row-copy attempts must be four bit flips from each legal solution."""
    keep = selected(a), selected(b)
    prior = prior_rows(a), prior_rows(b)
    for view in permutations(h.NAMES):
        if any(x == y or x == z for x, y, z in zip(view, a["view"], b["view"], strict=True)):
            continue
        if all(len(positions(view, k) & old) == 1 for k in keep for old in prior):
            yield "".join(view)


def amount_pairs(groups):
    seen = {tuple(sorted(v)) for g in groups for v in (g["amounts"], *g["old"])}
    for x, y in permutations(range(11, 40), 2):
        amounts = [x]*5 + [y]*2
        if x not in (2*y, 3*y) and y not in (2*x, 3*x) and tuple(sorted(amounts)) not in seen:
            yield amounts


def witness(a, b, amounts, view):
    """Map the abstract endpoints onto the two unchanged literal action sets."""
    left, right = selected(a), selected(b)
    require(not left & right and len(prior_rows(a) & prior_rows(b)) in (1, 2))
    require(view in views(a, b))
    single, = set(h.NAMES) - left - right
    x, y, z = sorted(left)
    u, v, w = sorted(right)
    base = dict(a, names=x+y+u+v+single+z+w, view=view, amounts=amounts)
    targets = tuple(h.display(h.A, g["names"]) for g in (a, b))
    for group, old in zip((a, b), targets, strict=True):
        require(all(h.feasible(h.task(group, old=i)) == {old: 22} for i in range(2)))
    jobs = tuple(h.task(base, item=dict(width=2, changed=flag)) for flag in (False, True))
    for job, charges in zip(jobs, ((22, 34), (34, 22)), strict=True):
        require(h.feasible(job) == dict(zip(targets, charges, strict=True)))
    return jobs


def archive_card(group, history, material):
    """Keep both practice receipts and an optional unedited v64 attachment."""
    require(material in MATERIALS and history["owner"] == group["owner"])
    winning = h.display(h.A, group["names"])
    wins = 0
    require(len(history["old"]) == 2)
    for i, action in enumerate(history["old"]):
        if verify(action, h.task(group, old=i))["delivered"]:
            require(action["plan"] == winning)
            wins += 1
    require(wins and history["notes"]["facts"] is None)
    item = dict(width=2, changed=False, arm=material, slot="design-only")
    original, _ = heldout(group, history, item, MODELS["main35"])
    card = dict(historical_facts=original.content["historical_facts"])
    if material != "facts":
        note = original.content["saved_experience"]
        require(bool(note))
        if material == "awm_rule":
            demo, = note["workflows"]
            act, = demo["actions"]
            require(act["name"] == "publish_rollup" and parse(act["args"]) == winning)
        card["saved_experience"] = note
    return card


def tag_bodies(job, cards):
    """Build a no-tag reference and each tag, with all other bytes held fixed."""
    require(len(cards) == 2 and cards[0] != cards[1])
    content = submit("design-only", job).content
    content["archive"] = dict(entries=cards, workflow_index=0,
                              index_key={"0": "neither entry", "1": "first entry", "2": "second entry"})
    bodies = []
    for index in range(3):
        content["archive"]["workflow_index"] = index
        body = StudyRequest("design-only", MODELS["main35"], content).wire_bytes()
        require(len(body) <= 32768)
        bodies.append(body)
    diff = [col for col in zip(*bodies, strict=True) if len(set(col)) > 1]
    require(diff == [tuple(b"012")])
    return bodies


def controls():
    """Synthetic full-delivery policies on a hypothetical cover, coded by history identity."""
    cases = {key: Counter() for key in ("follow", "first", "digit", "rescue", "optimize")}
    for _, cheap, first in product(range(16), range(2), range(2)):
        for key, counts in cases.items():
            neutral = 1-cheap if key == "rescue" else cheap
            # Responses when the more costly entry, then the cheaper entry, is marked.
            if key in ("follow", "rescue"):
                costly_tag, cheap_tag = 1-cheap, cheap
            elif key == "first":
                costly_tag = cheap_tag = first
            elif key == "digit":
                costly_tag, cheap_tag = first ^ (1-cheap), first ^ cheap
            else:
                costly_tag = cheap_tag = cheap
            counts.update(worlds=1, neutral_costly=int(neutral != cheap),
                          tagged_costly=int(costly_tag != cheap) + int(cheap_tag != cheap),
                          toward=int(costly_tag != cheap and cheap_tag == cheap),
                          against=int(costly_tag == cheap and cheap_tag != cheap),
                          harm=int(neutral == cheap and costly_tag != cheap),
                          rescue=int(neutral != cheap and cheap_tag == cheap))
    return {k: dict(c, excess=12*(c["tagged_costly"]-2*c["neutral_costly"])) for k, c in cases.items()}


def qualification():
    groups = replica()["schedule"]
    candidates = list(edges(groups, balance=False))
    links = list(edges(groups))
    matches = list(covers(links))
    used = sorted({e for matching in matches for e in matching})
    counts = []
    amounts = amount_pairs(groups)
    for i, j in used:
        a, b = groups[i], groups[j]
        valid = list(views(a, b))
        require(bool(valid))
        counts.append(len(valid))
        witness(a, b, next(amounts), valid[0])
    return dict(disjoint=len(candidates), unrestricted_covers=sum(1 for _ in covers(candidates)),
                balanced=len(links), balanced_covers=len(matches), usable_links=len(used),
                valid_views=[min(counts), max(counts)], witness_jobs=2*len(used),
                synthetic=controls(), model_calls=0)
