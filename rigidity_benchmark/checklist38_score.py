"""Same predeclared product endpoint on new evaluation-only slots."""
from collections import Counter

from research.build_reuse import canonical
from .checklist37_score import contrast, endpoint
from .checklist38_design import ARMS, CAP, STUDY, check_plan


def summarize(plan, report):
    check_plan(plan)
    if report["study"] != STUDY or len(report["rows"]) != CAP:
        raise ValueError("Incomplete study")
    results = iter(report["rows"])
    scenes = []
    for group in plan["schedule"]:
        for start in range(0, len(group["sequence"]), 4):
            block = group["sequence"][start:start+4]
            cells = {}
            for item in block:
                row = next(results)
                if (row["group"] != group["name"]
                        or canonical(item) != canonical({k: row[k] for k in item})):
                    raise ValueError("Changed assignment, source or order")
                mark = endpoint(row["outcome"], row["commands"], row["reference"], row["target"])
                cells[item["arm"]] = dict(slot=item["slot"], **mark)
            if set(cells) != set(ARMS):
                raise ValueError("Missing position")
            meta = {k: block[0][k] for k in ("scene", "source_scene", "writer", "target", "reference", "changed",
                                           "width", "rotation", "window", "examples")}
            delta = int(cells["F1"]["submitted"]) - int(cells["F0"]["submitted"])
            scenes.append(dict(**meta, block=group["owner"], order=list(cells), arms=cells, delta=delta))
    counts = {a: dict(Counter(s["arms"][a]["product"] for s in scenes)) for a in ARMS}
    return dict(scenes=scenes, counts=counts, registered=contrast(s["delta"] for s in scenes))
