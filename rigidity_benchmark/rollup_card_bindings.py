"""Design-only manipulation of the rendered card. No trial or transport entry point."""

from copy import deepcopy
from functools import lru_cache
from itertools import permutations, product
import json
import re

from research.build_reuse import canonical
from . import openness47_design as env
from .awm64_design import MODELS
from .awm64_memory import StudyRequest
from .awm64_trial import heldout
from .price44_request import remember
from .rollup43_request import ORDERS
from .rollup_matched_practice import cycles
from .rollup_material_scope import check_practice


ROLES = tuple(range(7))
CARDS = ("procedure", "awm_rule")
ALPHABETS = {"overlap": "ABCDEFG", "separate": "AHJKLMN"}
DIRECTIONS = ("keep", "reverse")
# Avoid editing the indefinite article. Both solutions omit canonical role 4.
TOKEN = re.compile(r"(?<![A-Za-z0-9_])[B-G](?![A-Za-z0-9_])")


def _check(condition):
    if not condition:
        raise ValueError("Invalid binding control")


def _targets(order, bits):
    return {order[i] for i, b in enumerate(bits) if b == "1"}


def _inverse(order):
    return tuple(order.index(i) for i in ROLES)


def _classes(order):
    return tuple(i < 5 for i in order)


@lru_cache(maxsize=1)
def layouts():
    """All admissible pairs. Entry i is the role whose letter replaces old role i."""
    candidates = [p for p in permutations(ROLES)
                  if all((p[i] == i) == (i == 4) for i in ROLES)]
    keep, reverse = ([p for p in candidates if _targets(p, env.A) == _targets(ROLES, bits)]
                     for bits in (env.A, env.B))
    pairs = []
    for left, right in product(keep, reverse):
        if _classes(left) != _classes(right) or _classes(_inverse(left)) != _classes(_inverse(right)):
            continue
        relative = tuple(right[left.index(i)] for i in ROLES)
        if cycles(relative) == (1, 2, 2, 2):
            pairs.append((left, right))
    _check(len(pairs) == 4)
    return tuple(pairs)


def _codes(names, mapping, alphabet):
    _check(sorted(names) == list(env.NAMES) and names[4] == "A")
    translate = dict(zip(env.NAMES, ALPHABETS[alphabet], strict=True))
    return {old: translate[names[mapping[i]]] for i, old in enumerate(names)}


def _render(text, codes):
    return TOKEN.sub(lambda match: codes[match[0]], text)


def _demo_check(text, original, codes, target, alphabet):
    """Reverse the complete relabeling of a demonstration, including its observation."""
    restored = json.loads(text)
    demo, = restored["workflows"]
    step, = demo["actions"]
    args = step["args"]
    marks = "".join(str(ORDERS.index(args[x])) for x in ALPHABETS[alphabet])
    _check(marks == target)
    reverse = {v: k for k, v in codes.items()}
    for row in demo["observation"]["streams"]:
        row["stream"] = reverse[row["stream"]]
    step["args"] = {reverse[k]: v for k, v in args.items()}
    _check(canonical(restored) == canonical(original))


def _wire(content, material):
    return StudyRequest("design-only", MODELS["main35"],
                        dict(content, saved_experience=material)).wire_bytes()


def _wire_match(reference, body, before, after):
    """Exact native wire difference restricted to aligned, single-letter edits."""
    _check(len(reference) == len(body) <= 32768 and len(before) == len(after))
    # Isolate the field even when a note matches another string in the request.
    def escaped(text):
        return canonical(canonical(text).decode("ascii"))[1:-1]

    key = b'\\"saved_experience\\":'
    needle = key + escaped(before)
    _check(reference.count(needle) == 1)
    _check(reference.replace(needle, key + escaped(after)) == body)
    edits = {m.start() for m in TOKEN.finditer(before)}
    _check(edits == {i for i, (a, b) in enumerate(zip(before, after, strict=True)) if a != b})
    return len(edits)


def diagnostic(group, history, changed, pair):
    """Return offline bytes and edit counts. Empty arm maps mean no manipulable token.

    Only applies to a complete practice card. Missing source materials are a
    separate eligibility issue, never a reason to redraw a practice history.
    """
    _check(type(changed) is bool and pair in layouts())
    _check(group["names"][4] == "A")
    _check(all(history["notes"].get(arm) for arm in CARDS))
    check_practice(group, history)
    item = dict(width=2, changed=changed, slot="design-only", arm="facts")
    common = deepcopy(heldout(group, history, item, MODELS["main35"])[0].content)
    for facts in common["historical_facts"]:
        for row in facts["job"]["streams"]:
            del row["stream"]
    _check("saved_experience" not in common)
    names = group["names"]
    targets = [env.display(bits, names) for bits in (env.A, env.B)]
    charges = (34, 22) if changed else (22, 34)
    _check(env.feasible(common["job"]) == dict(zip(targets, charges, strict=True)))
    bodies, edits = {}, {}
    for arm in CARDS:
        material = history["notes"][arm]
        # Render once, before changing names. Re-sorting keys after the change
        # would move action strings and introduce a second intervention.
        text = material if arm == "procedure" else canonical(material).decode("ascii")
        reference = _wire(common, text)
        edits[arm] = len(TOKEN.findall(text))
        bodies[arm] = {}
        if not edits[arm]:
            _check(arm == "procedure")
            continue
        for alphabet in ALPHABETS:
            for direction, mapping, target in zip(DIRECTIONS, pair, targets, strict=True):
                codes = _codes(names, mapping, alphabet)
                rendered = _render(text, codes)
                if arm == "awm_rule":
                    _demo_check(rendered, material, codes, target, alphabet)
                wire = _wire(common, rendered)
                _check(_wire_match(reference, wire, text, rendered) == edits[arm])
                bodies[arm][alphabet, direction] = wire
        _check(len(set(bodies[arm].values())) == 4)
    return bodies, edits


def writer_control(episodes):
    """Separate upstream candidate. Hold the two real receipts and save tool fixed."""
    _check(len(episodes) == 2)
    content = remember("design-only", episodes).content
    clause = " with these stream IDs"
    _check(content["assignment"].count(clause) == 1)
    neutral = dict(content, assignment=content["assignment"].replace(clause, ""))
    original, shorter = (StudyRequest("design-only", MODELS["main35"], m).wire_bytes()
                         for m in (content, neutral))
    _check(original.count(clause.encode()) == 1 and original.replace(clause.encode(), b"") == shorter)
    return original, shorter
