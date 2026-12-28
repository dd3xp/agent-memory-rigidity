"""Offline design check: classify the same material as a case or a candidate method.

No sampler, transport, natural text export or outcome reader. The codebook is
counterbalanced across histories and fixed within each history.
"""

from itertools import combinations, permutations

from research.build_reuse import canonical
from . import openness47_design as geometry
from .awm64_design import MODELS
from .awm64_memory import StudyRequest, rule_library
from .awm64_trial import heldout
from .rollup43_request import NAMES, ORDERS as OPERATIONS, valid_note
from .rollup_workflow_tag import MATERIALS, archive_card


LABELS = {
    "neutral": "unclassified past material",
    "record": "record of an earlier case",
    "method": "candidate method for similar jobs",
}
ORDERS = tuple(permutations(LABELS))


def check(ok):
    if not ok:
        raise ValueError("Inconsistent material or annotation")


def extra_pairs():
    """Six orders five times each, plus a pair sharing no code for any label."""
    return tuple((a, b) for a, b in combinations(ORDERS, 2)
                 if all(i != j for i, j in zip(a, b, strict=True)))


def _validate_demo(group, history):
    demo = history["notes"]["awm_rule"]
    eligible = []
    for i, action in enumerate(history["old"]):
        if action["delivered"]:
            args = {k: OPERATIONS[int(b)] for k, b in zip(NAMES, action["plan"], strict=True)}
            eligible.append(dict(task="rollup", observation=geometry.task(group, old=i),
                                 actions=[dict(name="publish_rollup", args=args)],
                                 outcome=dict(accepted=True, cost=action["cost"])))
    if "pick" in group:
        check(canonical(rule_library(eligible, group["pick"])) == canonical(demo))
    else:
        check(any(canonical(rule_library(eligible, j)) == canonical(demo) for j in (0, 1)))


def check_practice(group, history):
    cards = {a: archive_card(group, history, a) for a in MATERIALS}
    check(valid_note({"workflow": cards["procedure"]["saved_experience"]}))
    _validate_demo(group, history)
    check(len({canonical(c["historical_facts"]) for c in cards.values()}) == 1)
    old = geometry.display(geometry.A, group["names"])
    for changed in (False, True):
        offers = geometry.feasible(geometry.task(group, item=dict(width=2, changed=changed)))
        check(sorted(offers.values()) == [22, 34] and offers[old] == (34 if changed else 22))


def _variants(request, order):
    legend = {str(i): LABELS[name] for i, name in enumerate(order, 1)}
    bodies = {}
    for i, role in enumerate(order, 1):
        content = dict(request.content, historical_material_category=i, category_key=legend)
        body = StudyRequest("design-only", MODELS["main35"], content).wire_bytes()
        check(len(body) <= 32768)
        bodies[role] = body
    changes = [column for column in zip(*bodies.values(), strict=True) if len(set(column)) > 1]
    check(changes == [(ord("1"), ord("2"), ord("3"))])
    return bodies


def packet(group, history, changed, order):
    """Return nine in-memory bodies for one history and tariff, without a send path."""
    check(type(changed) is bool and order in ORDERS)
    check_practice(group, history)
    bare = set()
    variants = {}
    for arm in MATERIALS:
        item = dict(width=2, changed=changed, slot="design-only", arm=arm)
        request, matched = heldout(group, history, item, MODELS["main35"])
        bare.add(matched)
        variants[arm] = _variants(request, order)
    check(len(bare) == 1)
    check(len({b for codes in variants.values() for b in codes.values()}) == 9)
    return variants


def fixed_digit_bound():
    """Extrema over every homogeneous deterministic digit-only response on delivered orders."""
    # The five full sets cancel. For the last two histories, enumerate every
    # assignment of the old (=1) and alternative (=0) solutions to the digits.
    values = set()
    for pair in extra_pairs():
        for policy in range(8):
            def old(order, label):
                return (policy >> order.index(label)) & 1
            values.add(sum(old(order, "method") - old(order, "record") for order in pair))
    return min(values), max(values)
