"""Post-hoc feasibility accounting, using already audited decisions only."""
from collections import Counter

from . import distant49_design as design
from . import distant_jobs as jobs
from .distant49_score import anchor, verify
from .transfer50_design import ADMITTED, CAP, STUDY


BINS = ("not_three", "triple_wrong_amount", "volume_never_valid", "valid_only_at_wider_width",
        "delivered_core", "delivered_added")


def classify(group, row):
    spec = design.job(group, row)
    action = row["outcome"]
    record = verify(action, spec, anchor(group))
    if record["absent"]:
        raise ValueError("Breakdown requires a submitted plan")
    selection = frozenset(n for n, b in zip(jobs.NAMES, action["plan"], strict=True) if b == "1")
    widths = []
    for w in jobs.WIDTHS:
        job = jobs.heldout(group, group["layout"], w, row["changed"], False)
        if selection in jobs.options(job):
            widths.append(w)
    if widths and widths != list(jobs.WIDTHS[-len(widths):]):
        raise ValueError("Non-nested acceptance")
    if record["delivered"] != (row["width"] in widths):
        raise ValueError("Disagreement on delivery")
    if len(selection) != 3:
        return "not_three"
    if action["totals"]["amount"] != spec["target"]:
        return "triple_wrong_amount"
    if not widths:
        return "volume_never_valid"
    if not record["delivered"]:
        return "valid_only_at_wider_width"
    return "delivered_core" if widths[0] == 4 else "delivered_added"


def breakdown(plan, rows, scores):
    if scores["study"] != STUDY or not scores["complete"] or len(rows) != CAP:
        raise ValueError("Requires full verified panel")
    slots = design.allowed_slots(plan)
    groups = {g["owner"]: g for g in plan["schedule"]}
    used, matrix, counts = set(), set(), Counter()
    for row in rows:
        s, owner, changed, w, arm = (row[k] for k in ("slot", "owner", "changed", "width", "arm"))
        meta = slots[s]
        key = owner, changed, w, arm
        if (s in used or key in matrix or arm not in ("facts", "procedure") or meta["phase"] != "evaluation"
                or owner != meta["block"] or changed is not meta["changed"] or w != meta["width"]):
            raise ValueError("Invalid panel membership")
        used.add(s)
        matrix.add(key)
        counts[changed, w, arm, classify(groups[owner], row)] += 1
    if len({key[0] for key in matrix}) != ADMITTED:
        raise ValueError("Unexpected enrollment count")
    records = []
    for changed in (False, True):
        for arm in ("facts", "procedure"):
            for w in jobs.WIDTHS:
                cell, = [c for c in scores["cells"] if c["changed"] is changed and c["width"] == w]
                values = [counts[changed, w, arm, name] for name in BINS]
                if sum(values) != ADMITTED or sum(values[-2:]) != cell[arm]["delivered"]:
                    raise ValueError("Cell total mismatch")
            totals = {name: sum(counts[changed, w, arm, name] for w in jobs.WIDTHS) for name in BINS}
            records.append(dict(changed=changed, arm=arm, **totals))
    return dict(post_hoc=True, submitted=CAP, wider_than_four=CAP*3//4, groups=records)
