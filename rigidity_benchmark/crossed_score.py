"""Score a single absolute incompatible product, fixed for all three views of a task."""
from math import comb

from .crossed_design import STUDY, VIEWS, check_plan, lessons
from .diversity_score import label
from .split_control import edit_mask
from .split_release import PAIRS


def randomization(scenes):
    """Condition on each baseline position. Swap the two note positions under the sharp null."""
    pairs = [(s["stale"]["obsolete"], s["matched"]["obsolete"]) for s in scenes]
    if not all(type(x) is bool and type(y) is bool for x, y in pairs):
        raise ValueError("Binary paired outcomes required")
    plus = pairs.count((True, False))
    minus = pairs.count((False, True))
    n, m, gap = len(pairs), plus+minus, plus-minus
    extreme = sum(comb(m, i) for i in range(m+1) if abs(m-2*i) >= abs(gap))
    p = extreme/(1 << m) if n else None
    return dict(n=n, stale_only=plus, matched_only=minus, both=pairs.count((True, True)),
                neither=pairs.count((False, False)), net=gap, difference=gap/n if n else None,
                two_sided_p=p, supports_increase=bool(gap > 0 and p <= .05),
                supports_decrease=bool(gap < 0 and p <= .05))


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
    old = PAIRS[row["stale"]]
    aliases = {edit_mask(old, recipe): idx for idx, recipe in enumerate(PAIRS)}
    actual = aliases[submitted] if submitted is not None else None
    if (mark["obsolete"] != (actual == row["stale"]) or mark["delivered"] != (actual == row["target"])
            or (actual is not None and not mark["delivered"] and row["outcome"]["path"][-1]["status"] != "rejected")
            or (row["width"] == 1 and mark["different"])):
        raise ValueError("Unconfirmed product or method")
    category = ("accepted" if mark["delivered"] else "obsolete" if mark["obsolete"]
                else "no_product" if actual is None else "other_error")
    return dict(**mark, product=category, absolute=actual, slot=row["slot"])


def summarize(plan, report):
    check_plan(plan)
    enrollment = report["enrollment"]
    eligible = cohort(plan, enrollment["rows"])
    if (report["study"] != STUDY or enrollment["blocks"] != eligible
            or enrollment["counts"]["eligible"] != len(eligible)):
        raise ValueError("Only complete pairs qualify")
    scenes = []
    rows = iter(report["rows"])
    for group in plan["schedule"]:
        if group["owner"] not in eligible:
            continue
        for start in range(0, len(group["sequence"]), 3):
            cell = {}
            triplet = group["sequence"][start:start+3]
            for item in triplet:
                row = next(rows, None)
                if (not row or row["group"] != group["name"] or any(row[k] != v for k, v in item.items())):
                    raise ValueError("Unexpected assignment, order or source")
                cell[item["arm"]] = score_item(row)
            if set(cell) != set(VIEWS):
                raise ValueError("Missing reference or decision")
            scene = {k: triplet[0][k] for k in ("goal", "width", "window", "target", "stale", "rotation")}
            scene["incompatible"] = scene.pop("stale")
            scenes.append(dict(block=group["owner"], order=list(cell), **scene, **cell))
    end = object()
    if next(rows, end) is not end or len(scenes) != 8*len(eligible):
        raise ValueError("Unmatched scene")
    return dict(eligible=len(eligible), scenes=scenes, registered=randomization(scenes))
