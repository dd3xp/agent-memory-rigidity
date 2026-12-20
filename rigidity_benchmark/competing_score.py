"""Compare two actual incompatible products on a common scale, including non-submissions."""
from collections import Counter

from .competing_design import STUDY, VIEWS, assignments, check_plan, lessons
from .diversity_score import label
from .split_control import edit_mask
from .split_release import PAIRS


def contrast(target, east, west):
    if any(x is not None and (type(x) is not int or x not in range(4)) for x in (east, west)):
        raise ValueError("Unknown product")
    orders = assignments(target)
    votes = {orders["east"]: 1, orders["west"]: -1}
    return votes.get(east, 0) - votes.get(west, 0)


def randomization(values):
    """Two-sided conditional E/W swap test. Keep each scene's observed magnitude."""
    masses = Counter({0: 1})
    hist = Counter()
    total = 0
    for value in values:
        if type(value) is not int or value not in range(-2, 3):
            raise ValueError("Invalid contrast")
        hist[value] += 1
        total += value
        following = Counter()
        for k, count in masses.items():
            following[k+value] += count
            following[k-value] += count
        masses = following
    n = sum(hist.values())
    extreme = sum(v for k, v in masses.items() if abs(k) >= abs(total))
    if sum(masses.values()) != 2**n:
        raise ValueError("Incorrect assignment count")
    p = extreme/(2**n) if n else None
    return dict(n=n, net=total, rate=total/(2*n) if n else None, two_sided_p=p,
                counts={str(k): hist[k] for k in range(-2, 3)}, extreme=extreme, assignments=2**n,
                supports_following=bool(total > 0 and p <= .05), supports_reverse=bool(total < 0 and p <= .05))


def cohort(plan, rows):
    if ([r["owner"] for r in rows] != [h.owner for h in lessons()]
            or any(type(r["owner"]) is not int or type(r["note"]) is not bool or type(r["deliveries"]) is not int
                   or r["deliveries"] not in range(3) or r["staged"] is not bool(r["deliveries"] and r["note"])
                   for r in rows)):
        raise ValueError("Inconsistent enrollment")
    sources = {r["owner"] for r in rows if r["staged"]}
    return [g["owner"] for g in plan["schedule"] if sources.issuperset(g["sources"])]


def score_item(row):
    mark = label(row)
    submitted = mark["submitted"]
    old = PAIRS[row["reference"]]
    aliases = {edit_mask(old, recipe): idx for idx, recipe in enumerate(PAIRS)}
    actual = aliases[submitted] if submitted is not None else None
    if (mark["obsolete"] != (actual == row["reference"]) or mark["delivered"] != (actual == row["target"])
            or (actual is not None and not mark["delivered"] and row["outcome"]["path"][-1]["status"] != "rejected")
            or (row["width"] == 1 and mark["different"])):
        raise ValueError("Unconfirmed product or method")
    by_order = {idx: arm for arm, idx in assignments(row["target"]).items()}
    category = {"none": "no_product", "matched": "accepted"}.get(by_order[actual], by_order[actual])
    # 'obsolete' in the single-reference helper means the east-only graph origin.
    # A note match here must follow the assigned history in this position.
    mark.pop("obsolete")
    mark.pop("partial")
    supplied = row["source_order"]
    follows = supplied is not None and actual == supplied
    return dict(**mark, product=category, absolute=actual, follows=follows, source=supplied,
                owner=row["note_owner"], slot=row["slot"])


def summarize(plan, report):
    check_plan(plan)
    enrollment = report["enrollment"]
    eligible = cohort(plan, enrollment["rows"])
    if (report["study"] != STUDY or enrollment["blocks"] != eligible
            or enrollment["counts"]["eligible"] != len(eligible)):
        raise ValueError("Only complete panels qualify")
    scenes = []
    rows = iter(report["rows"])
    for group in plan["schedule"]:
        if group["owner"] not in eligible:
            continue
        for start in range(0, len(group["sequence"]), 5):
            cell = {}
            window = group["sequence"][start:start+5]
            for item in window:
                row = next(rows, None)
                if (not row or row["group"] != group["name"] or any(row[k] != v for k, v in item.items())):
                    raise ValueError("Unexpected assignment, order or source")
                cell[item["arm"]] = score_item(row)
            if set(cell) != set(VIEWS):
                raise ValueError("Missing reference or decision")
            scene = {k: window[0][k] for k in ("goal", "width", "window", "target", "reference", "rotation")}
            scene["delta"] = contrast(scene["target"], cell["east"]["absolute"], cell["west"]["absolute"])
            scenes.append(dict(block=group["owner"], order=list(cell), **scene, **cell))
    end = object()
    if next(rows, end) is not end or len(scenes) != 8*len(eligible):
        raise ValueError("Unmatched scene")
    return dict(eligible=len(eligible), scenes=scenes, registered=randomization(s["delta"] for s in scenes))
