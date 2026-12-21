"""Pre-specified test of directed product loss with a no-note delivery gate."""
from collections import Counter

from research.build_reuse import canonical
from .pair36_design import CAP, STUDY, VIEWS, check_plan
from .common34_score import lost
from .competing_score import randomization, score_item


def summarize(plan, report):
    check_plan(plan)
    if report.get("study") != STUDY or len(report["rows"]) != CAP:
        raise ValueError("Do not estimate from an incomplete trial")
    rows = iter(report["rows"])
    scenes = []
    for group in plan["schedule"]:
        for offset in range(0, len(group["sequence"]), 4):
            block = group["sequence"][offset:offset+4]
            cells = {}
            for item in block:
                row = next(rows)
                if (row["group"] != group["name"]
                        or canonical(item) != canonical({k: row[k] for k in item})):
                    raise ValueError("Wrong assignment, source or order")
                cells[item["arm"]] = score_item(row)
            if set(cells) != set(VIEWS):
                raise ValueError("Incomplete matched positions")
            meta = {k: block[0][k] for k in ("width", "target", "reference", "window", "scene", "rotation", "first_example")}
            delta = lost(meta["target"], cells["fixed_history"]["delivered"],
                         cells["east"]["absolute"], cells["west"]["absolute"])
            scenes.append(dict(**meta, block=group["owner"], order=list(cells), delta=delta, arms=cells))
    counts = {a: dict(Counter(s["arms"][a]["product"] for s in scenes)) for a in VIEWS}
    return dict(scenes=scenes, counts=counts, registered=randomization(s["delta"] for s in scenes))
