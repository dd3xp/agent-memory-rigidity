"""Score only a verified terminal prefix. Release point summaries only at full coverage."""

from research.build_reuse import canonical
from . import distant49_design as original
from .distant49_aggregate import cell, contrast, linear
from .distant49_score import anchor, trend, verify
from .transfer50_design import ADMITTED, CAP, STUDY, bounds, lock


def summarize(plan, histories, allocation, previous_slots, pin, rows):
    _, expected = lock(plan, histories, allocation, previous_slots)
    if canonical(pin) != canonical(expected) or len(rows) > CAP:
        raise ValueError("Changed transfer lock or coverage")
    assignment = original.assign(plan, allocation)
    index = {x["slot"]: (g, x) for g in plan["schedule"] for x in g["sequence"]}
    observed, tables = {}, {}
    for slot, row in zip(expected["order"][:len(rows)], rows, strict=True):
        g, x = index[slot]
        arm = assignment[slot]
        info = dict(**x, owner=g["owner"], arm=arm)
        if canonical(info) != canonical({k: v for k, v in row.items() if k != "outcome"}):
            raise ValueError("Unexpected sequence, arm or instance")
        result = verify(row["outcome"], original.job(g, x), anchor(g))
        observed[slot] = result["old"]
        table = tables.setdefault(g["owner"], {})
        table.setdefault((x["width"], x["changed"]), {})[arm] = result

    report = dict(study=STUDY, histories=ADMITTED, complete=len(rows) == CAP,
                  pairs=len(rows)//2, unmatched=len(rows) % 2,
                  ranges=bounds(plan, pin, allocation, observed))
    if not report["complete"]:
        return report
    paths = list(tables.values())
    if len(paths) != ADMITTED or any(set(p) != set(original.CONDITIONS) for p in paths):
        raise ValueError("Incomplete conditions")
    for p in paths:
        for (_, changed), pair in p.items():
            a, f = pair["procedure"], pair["facts"]
            joint = a["delivered"] and f["delivered"]
            delta = int(a["old"]) - int(f["old"])
            pair.update(joint=joint, delta=delta, cost=a["price"]-f["price"] if joint else None,
                        old_cost=(12*delta if changed else 0) if joint else None)
    report.update(
        cells=[cell(paths, w, flag) for w, flag in original.CONDITIONS],
        changed=contrast(paths, True), stable=contrast(paths, False),
        difference=linear([trend([p[w, True]["delta"]-p[w, False]["delta"]
                                  for w in original.WIDTHS]) for p in paths]))
    for key in ("changed", "stable", "difference"):
        value = (report[key] if key == "difference" else report[key]["slope"])["mean_slope"]
        if report["ranges"][key]["slope"] != [value, value]:
            raise ValueError("Slope reconstructed inconsistently")
    return report
