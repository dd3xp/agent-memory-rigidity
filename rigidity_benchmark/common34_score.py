"""A signed source match counts only on a lost delivery under identical common records."""
from .common34_design import STUDY, VIEWS, check_plan
from .competing_score import contrast, randomization, score_item


def cohort(plan, rows):
    if len(rows) != len(plan["acquisition"]):
        raise ValueError("Lost history")
    staged = set()
    for entry, row in zip(plan["acquisition"], rows, strict=True):
        if (type(row["owner"]) is not int or row["owner"] != entry["lesson"]["owner"]
                or type(row["note"]) is not bool or type(row["deliveries"]) is not int
                or row["deliveries"] not in range(3)
                or row["staged"] is not bool(row["deliveries"] and row["note"])):
            raise ValueError("Invalid eligibility")
        if row["staged"]:
            staged.add(row["owner"])
    return [g["owner"] for g in plan["schedule"] if staged.issuperset(g["sources"])]


def lost(target, baseline, east, west):
    """Keep a zero for every scene in which the facts control did not deliver."""
    value = contrast(target, east, west)
    if type(baseline) is not bool:
        raise ValueError("Missing reference decision")
    return value if baseline else 0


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
        for start in range(0, len(group["sequence"]), 4):
            cell = {}
            window = group["sequence"][start:start+4]
            for item in window:
                row = next(rows, None)
                if (not row or row["group"] != group["name"] or any(row[k] != v for k, v in item.items())):
                    raise ValueError("Unexpected assignment, order or source")
                cell[item["arm"]] = score_item(row)
            if set(cell) != set(VIEWS):
                raise ValueError("Missing common reference or decision")
            scene = {k: window[0][k] for k in ("scene", "goal", "width", "window", "target", "reference", "rotation")}
            delta = lost(scene["target"], cell["fixed_history"]["delivered"],
                         cell["east"]["absolute"], cell["west"]["absolute"])
            scenes.append(dict(block=group["owner"], order=list(cell), delta=delta, **scene, **cell))
    end = object()
    if next(rows, end) is not end or len(scenes) != 8*len(eligible):
        raise ValueError("Unmatched scene")
    return dict(eligible=len(eligible), scenes=scenes, registered=randomization(s["delta"] for s in scenes))
