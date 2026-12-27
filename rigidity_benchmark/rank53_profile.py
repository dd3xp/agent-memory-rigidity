"""Post-registration diagnostic. Match original items and reconstruct paid gaps by graph region."""

from itertools import product

from . import rank53_design as design
from . import rank53_score as score
from .pick52_score import ARMS, OPEN, joint


PARTS = ("region", "local_items", "remote_price")


def terms(changed, outside, retained, price):
    """All terms are nonnegative on an accepted open choice; the reference bill is 12."""
    if not 0 <= retained <= 3 or (outside and retained):
        raise ValueError("Inconsistent original-item match")
    if changed:
        result = (0 if outside else 6, 2*retained, price-12 if outside else 0)
    else:
        result = (6 if outside else 0, 0 if outside else 2*(3-retained), price-18 if outside else 0)
    if min(result) < 0 or sum(result) != price-12:
        raise ValueError("Bill is incompatible with the displayed graph")
    return result


def profile(g, action, metrics, changed):
    """Exclude unsuccessful decisions from the conditional price comparison only."""
    if not metrics["delivered"]:
        return None
    original = design.base.encode(g, design.base.OLD)
    retained = sum(action["choices"][k] == v for k, v in original.items())
    outside = bool(metrics["remote"])
    if metrics["old"] != (retained == 3):
        raise ValueError("Old choice mismatch")
    region = "remote" if outside else f"local_{retained}"
    return region, terms(changed, outside, retained, metrics["delivered_work"])


def signed(left, right):
    return [a-b for a, b in zip(left, right, strict=True)]


def group(rows):
    counts = {arm: dict.fromkeys(("remote", "local_0", "local_1", "local_2", "local_3", "miss"), 0)
              for arm in ARMS}
    work = {arm: [0, 0, 0] for arm in ARMS}
    gap, matched = 0, 0
    for decisions, profiles in rows:
        both = joint(decisions)
        for arm in ARMS:
            item = profiles[arm]
            counts[arm][item[0] if item else "miss"] += 1
            if both:
                work[arm] = [a+b for a, b in zip(work[arm], item[1], strict=True)]
        if both:
            matched += 1
            gap += decisions["procedure"]["delivered_work"]-decisions["facts"]["delivered_work"]
    parts = signed(*(work[k] for k in ARMS))
    if sum(parts) != gap:
        raise ValueError("Pair reconstruction failed")
    return dict(n=len(rows), counts=counts, joint=matched, joint_excess=work if matched else None,
                signed_parts=dict(zip(PARTS, parts, strict=True)) if matched else None,
                paid_gap=gap if matched else None)


def review(plan, report):
    data = score.panels(plan, report)
    families = [g for g, e in zip(plan["schedule"], report["enrollment"], strict=True) if e["admitted"]]
    actions = {(r["owner"], r["width"], r["changed"], r["interior"], r["arm"]): r["outcome"]
               for r in report["rows"]}
    result = []
    for c, i in product((False, True), repeat=2):
        groups = []
        for g, panel in zip(families, data, strict=True):
            for w in OPEN:
                pair = panel[w, c, i]
                items = {a: profile(g, actions[g["owner"], w, c, i, a], pair[a], c) for a in ARMS}
                groups.append((pair, items))
        result.append(dict(changed=c, interior=i, **group(groups)))
    return result
