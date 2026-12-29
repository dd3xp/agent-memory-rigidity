"""Prospective independent panels for the card-only control. No entropy, transport or file writes."""
from collections import defaultdict
from itertools import permutations, product
import json
from random import Random
import re

from research.build_reuse import canonical, digest
from . import openness47_design as env
from .awm64_design import MODELS, replica
from .awm64_memory import StudyRequest
from .awm64_trial import heldout
from .openness47_score import verify
from .rollup43_request import valid_note
from .rollup_card_bindings import ALPHABETS, CARDS, DIRECTIONS, TOKEN, diagnostic, layouts
from .rollup_material_scope import _validate_demo
from .rollup_workflow_tag import MATERIALS, amount_pairs

STUDY = "rollup-bindings-holdout-1"
MODEL = MODELS["main35"]
HISTORIES = 24
PRICES = ("stable", "changed")
BLOCKS = tuple(product(PRICES, ("natural", *CARDS)))
VARIANTS = tuple(product(ALPHABETS, DIRECTIONS))
# All ordered adjacencies occur once over the six circular offsets.
WILLIAMS = (0, 1, 5, 2, 4, 3)
EDITED = 16
NATURAL = 6
PER_OWNER = 3 + EDITED + NATURAL
ALIAS = re.compile(r"(?<![A-Za-z0-9_])[HJKLMN](?![A-Za-z0-9_])")


def _check(ok):
    if not ok:
        raise ValueError("Inconsistent card holdout")


def _target(values):
    return sum(x for x, b in zip(values, env.A, strict=True) if b == "1")


def _profile(v):
    # Within the first two pairs the amount, tariff and solution roles coincide.
    return (*sorted(v[:2]), *sorted(v[2:4]), *v[4:])


def _jobs(rng, count=HISTORIES):
    original = replica()["schedule"]
    seen = {tuple(sorted(v)) for g in original for v in (g["amounts"], *g["old"])}
    targets = {_target(g["amounts"]) for g in original}
    profiles = {_profile(g["volumes"][1]) for g in original}
    choices = defaultdict(list)
    for values in amount_pairs(original):
        if _target(values) not in targets:
            choices[_target(values)].append(values)
    for target in rng.sample(sorted(choices), count):
        amounts = rng.choice(choices[target])
        # Filter only public task geometry, never a memory or a model answer.
        while True:
            old = env.old_jobs(rng)
            keys = {tuple(sorted(v)) for v in (amounts, *old)}
            if len(keys) == 3 and not seen.intersection(keys):
                seen.update(keys)
                break
        while True:
            v = env.volumes(rng)
            key = _profile(v[1])
            if key not in profiles:
                profiles.add(key)
                break
        yield dict(amounts=amounts, old=old, volumes=v,
                   jitter=[[s, -s, 0, 0, 0, 0, 0] for s in (-1, 1)])


def _histories(rng):
    strata = []
    for index in range(len(layouts())):
        # Every role other than the anchor gets each letter once per layout.
        names = rng.sample("BCDEFG", 6)
        shifts = rng.sample(range(6), 6)
        block_names = rng.sample(BLOCKS, 6)
        picks = rng.sample([0, 1] * 3, 6)
        for offset, (shift, pick) in enumerate(zip(shifts, picks, strict=True)):
            letters = names[shift:] + names[:shift]
            letters.insert(4, "A")
            visits = [block_names[(x + offset) % 6] for x in WILLIAMS]
            strata.append(dict(names="".join(letters), pick=pick, layout=index, visits=visits,
                               view="".join(rng.sample(env.NAMES, 7))))
    rng.shuffle(strata)
    return strata


def _orders(rng):
    out = {}
    for block in BLOCKS:
        if block[1] == "natural":
            orders = list(permutations(MATERIALS)) * 4
        else:
            orders = list(permutations(VARIANTS))
        _check(len(orders) == HISTORIES)
        rng.shuffle(orders)
        out[block] = orders
    return out


def candidate(seed, *, synthetic):
    """Domain separated, deterministic schedule. The caller supplies the seed."""
    _check(type(synthetic) is bool and isinstance(seed, str) and re.fullmatch("[0-9a-f]{64}", seed))
    domain = "example" if synthetic else "allocation"

    def rng(name):
        return Random(digest(canonical([STUDY, domain, name, seed])))

    slots = iter(f"formal-{i:04}" for i in range(1, HISTORIES * PER_OWNER + 1))
    people = _histories(rng("roles"))
    groups = []
    for i, (person, job) in enumerate(zip(people, _jobs(rng("geometry")), strict=True), 1):
        group = dict(**person, **job, owner=i, practice=[next(slots), next(slots)],
                     writing={"procedure": next(slots)})
        env.qualify_geometry(group)
        groups.append(group)
    orders, stream, random = _orders(rng("within")), [], rng("between")
    for visit in range(6):
        for g in random.sample(groups, len(groups)):
            price, block = g["visits"][visit]
            for label in orders[price, block].pop():
                if block == "natural":
                    cell = [price, label, "natural", "original"]
                else:
                    cell = [price, block, *label]
                stream.append(dict(slot=next(slots), owner=g["owner"], cell=cell))
    _check(not any(orders.values()) and next(slots, None) is None)
    return json.loads(canonical(dict(study=STUDY, synthetic=synthetic, groups=groups, sequence=stream)))


def validate(plan, seed, *, synthetic):
    _check(canonical(plan) == canonical(candidate(seed, synthetic=synthetic)))


def availability(group, history):
    """Practice-only gate. Keep every owner and count each reason independently."""
    _check(set(history) == {"owner", "old", "notes"} and type(history["owner"]) is int)
    _check(history["owner"] == group["owner"] and len(history["old"]) == 2)
    notes = history["notes"]
    _check(set(notes) in (set(MATERIALS), {*MATERIALS, "awm_lm"}))
    _check(notes["facts"] is None and notes.get("awm_lm") is None)
    successes = sum(verify(r, env.task(group, old=i))["delivered"]
                    for i, r in enumerate(history["old"]))
    _validate_demo(group, history)
    note = notes["procedure"]
    _check(note is None or valid_note({"workflow": note}))
    tokens = TOKEN.findall(note or "")
    aliases = ALIAS.findall(note or "")
    return dict(successes=successes, written=note is not None, distinct=len(set(tokens)),
                edits=len(tokens), alias_occurrences=len(aliases),
                comparable=bool(successes and tokens and not aliases))


def _unpack(body):
    text = json.loads(body)["contents"][0]["parts"][0]["text"]
    content = json.loads(text)
    _check(StudyRequest("offline", MODEL, content).wire_bytes() == body)
    return content


def _cells(group, history, available):
    cells = {}
    for price in PRICES:
        changed = price == "changed"
        for arm in MATERIALS:
            if arm != "facts" and history["notes"][arm] is None:
                continue
            item = dict(slot="offline", width=2, changed=changed, arm=arm)
            content = heldout(group, history, item, MODEL)[0].content
            cells[price, arm, "natural", "original"] = content
        if not available["comparable"]:
            continue
        requests, edits = diagnostic(group, history, changed, layouts()[group["layout"]])
        _check(edits["procedure"] == available["edits"])
        for arm, variants in requests.items():
            for (alphabet, direction), body in variants.items():
                cells[price, arm, alphabet, direction] = _unpack(body)
    _check(len(cells) == 2 * (1 + available["written"] + bool(available["successes"]))
           + EDITED * available["comparable"])
    return cells


def materialize(plan, seed, histories, *, synthetic):
    """Original and paired edited arms. Missing slots stay explicit and cannot be reused."""
    validate(plan, seed, synthetic=synthetic)
    status, contents = {}, {}
    for group, history in zip(plan["groups"], histories, strict=True):
        k = group["owner"]
        status[k] = availability(group, history)
        contents[k] = _cells(group, history, status[k])
    jobs, withheld, seen = [], [], set()
    for position in plan["sequence"]:
        owner, slot, cell = (position[x] for x in ("owner", "slot", "cell"))
        body = contents[owner].pop(tuple(cell), None)
        if body is None:
            withheld.append(position)
            continue
        request = StudyRequest(slot, MODEL, body)
        _check(len(request.wire_bytes()) <= 32768 and request.payload_sha256 not in seen)
        seen.add(request.payload_sha256)
        jobs.append((request, owner, tuple(cell)))
    _check(not any(contents.values()) and len(jobs) + len(withheld) == HISTORIES * (NATURAL + EDITED))
    return status, jobs, withheld
