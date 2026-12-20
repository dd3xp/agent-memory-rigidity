"""Registered paired switches, conditional on all sources and the third position."""
from collections import Counter

from research.build_reuse import canonical
from .bank_exposure import MODES, flows
from .bank35_design import CAP, STUDY, VIEWS, check_plan
from .competing_score import score_item


def paired(scenes):
    return [dict(scene=s["scene"], arm=arm,
                 products={m: s["arms"][arm][m]["product"] for m in MODES})
            for s in scenes for arm in ("east", "west")]


def endpoints(cells):
    primary = flows(cells, "empty")
    secondary = flows(cells, "masked")
    return dict(primary=primary, secondary=secondary,
                secondary_confirmatory=primary["supports_recovery"],
                joint_recovery=primary["supports_recovery"] and secondary["supports_recovery"])


def summarize(plan, report):
    check_plan(plan)
    if report.get("study") != STUDY or len(report["rows"]) != CAP:
        raise ValueError("Do not estimate from an incomplete trial")
    rows = iter(report["rows"])
    scenes = []
    for group in plan["schedule"]:
        for offset in range(0, len(group["sequence"]), 12):
            block = group["sequence"][offset:offset+12]
            cells = {a: {} for a in VIEWS}
            for item in block:
                row = next(rows)
                if (row["group"] != group["name"]
                        or canonical(item) != canonical({k: row[k] for k in item})):
                    raise ValueError("Wrong assignment, source or order")
                cells[item["arm"]][item["mode"]] = score_item(row)
            if any(set(c) != set(MODES) for c in cells.values()):
                raise ValueError("Incomplete matched positions")
            meta = {k: block[0][k] for k in ("width", "target", "reference", "window", "scene", "rotation")}
            scenes.append(dict(**meta, block=group["owner"], arms=cells))
    counts = {a: {m: dict(Counter(s["arms"][a][m]["product"] for s in scenes))
                  for m in MODES} for a in VIEWS}
    return dict(scenes=scenes, counts=counts, registered=endpoints(paired(scenes)))
