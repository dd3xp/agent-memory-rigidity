"""Reconstruct displayed choices, the display interaction and within-history width changes."""

from research.build_reuse import canonical
from . import rank53_design as d
from .pick52_score import ARMS, OPEN, WIDE, admissions, cell, contrast, verify


def panels(plan, report):
    d.allowed_slots(plan)
    entries = admissions(plan, report["histories"])
    if report["study"] != d.STUDY or canonical(report["enrollment"]) != canonical(entries):
        raise ValueError("Study or enrollment changed")
    arms = d.assign(plan, report["allocation"])
    rows = iter(report["rows"])
    result = []
    for g, e in zip(plan["schedule"], entries, strict=True):
        if not e["admitted"]:
            continue
        panel = {}
        for x in g["sequence"]:
            row = next(rows, {})
            arm = arms[x["slot"]]
            if canonical({k: v for k, v in row.items() if k != "outcome"}) != canonical(
                    dict(**x, owner=g["owner"], arm=arm)):
                raise ValueError("Unmatched row")
            w, c, i = x["width"], x["changed"], x["interior"]
            spec = d.job(g, x)
            values = verify(g, spec, row["outcome"], w)
            limit = g["limits"][1]
            values["above_ten"] = int(values["delivered"] and abs(row["outcome"]["error"]) > limit)
            if values["above_ten"] and (w not in WIDE or not values["remote"] or values["optimal"]):
                raise ValueError("An added combination cannot be an optimum or local")
            panel.setdefault((w, c, i), {})[arm] = values
        if set(panel) != set(d.CELLS) or any(set(pair) != set(ARMS) for pair in panel.values()):
            raise ValueError("Incomplete paired history")
        result.append(panel)
    if len(report["rows"]) != 2*len(d.CELLS)*len(result):
        raise ValueError("Unassigned rows")
    return result


def by_display(stats):
    stats["interior"] = stats.pop("many")
    return stats


def signs(values):
    return dict(positive=sum(v > 0 for v in values), tied=values.count(0), negative=sum(v < 0 for v in values))


def transitions(panels, changed, arm):
    counts = dict(kept=0, returned=0, left=0, neither=0)
    states = (("neither", "returned"), ("left", "kept"))
    for panel in panels:
        for w in OPEN:
            a, b = (panel[w, changed, i][arm]["old"] for i in (False, True))
            counts[states[a][b]] += 1
    return counts


def interaction(data, changed):
    def rate_part(p, w, interior):
        return p[w, changed, interior]["procedure"]["old"] - p[w, changed, interior]["facts"]["old"]
    contrasts = [contrast(data, changed, i) for i in (False, True)]
    deltas = [b-a for a, b in zip(*(r["totals"] for r in contrasts), strict=True)]
    sums = [sum(rate_part(p, w, True)-rate_part(p, w, False) for w in OPEN) for p in data]
    changes = {a: transitions(data, changed, a) for a in ARMS}
    arm_delta = [changes[a]["returned"]-changes[a]["left"] for a in ARMS]
    numerator = sum(sums)
    if not numerator == sum(deltas) == arm_delta[0]-arm_delta[1]:
        raise ValueError("Unreconciled interaction")
    old_totals = [sum(c["totals"]) for c in contrasts]
    decomp = {}
    if changed:
        for key in ("old_vs_cheaper", "old_vs_failure"):
            values = []
            for i in (False, True):
                cells = [cell(data, w, True, i) for w in OPEN]
                values.append(sum(r["procedure"][key]-r["facts"][key] for r in cells))
            decomp[key] = values
        if old_totals != [sum(col) for col in zip(*decomp.values(), strict=True)]:
            raise ValueError("Expensive original choice not accounted for")
    direction = signs(sums)
    rising = [v["adjacent"] for v in contrasts]
    return dict(changed=changed, by_width=deltas, numerator=numerator, denominator=4*len(data),
                old_differences=old_totals, signs=direction, transitions=changes, partition=decomp,
                floor=not any(v["kept"]+v["returned"]+v["left"] for v in changes.values()),
                increasing=[min(v) >= 0 and max(v) > 0 for v in rising],
                slope_difference=contrasts[1]["numerator"]-contrasts[0]["numerator"],
                slope_denominator=10*len(data))


def summarize(plan, report):
    data = panels(plan, report)
    n = len(data)
    if not n:
        return dict(estimate=False, admissions=0, pairs=0, directional=None)
    main = interaction(data, True)
    directional = (n >= 2 and main["signs"]["positive"] >= 2
                   and main["numerator"] > 0 and main["old_differences"][1] > 0)
    return dict(estimate=True, admissions=n, pairs=n*len(d.CELLS),
                directional=directional, changed=main, stable=interaction(data, False),
                cells=[by_display(cell(data, *args)) for args in d.CELLS],
                slopes=[by_display(contrast(data, c, i)) for c in (False, True) for i in (False, True)])
