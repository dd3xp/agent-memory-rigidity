"""Paired original choices, delivered charges and location on the feasible graph."""

from research.build_reuse import canonical
from . import breadth54_design as d
from .pick52_score import ARMS, OPEN, WIDE, admissions, joint, verify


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
            w, c, i = x["width"], x["changed"], x["split"]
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


def add_comparisons(pair):
    for a, b in (ARMS, ARMS[::-1]):
        current, other = pair[a], pair[b]
        both = current["delivered"] and other["delivered"]
        paid = current["delivered_work"]
        price = other["delivered_work"]
        current.update(
            component=current["old"] + current["local_other"],
            old_vs_cheaper=int(current["old"] and both and paid > price),
            old_vs_dearer=int(current["old"] and both and paid < price),
            old_vs_failure=int(current["old"] and not other["delivered"]),
            only=int(current["delivered"] and not both),
            lower=int(both and paid < price),
            joint_work=paid if both else 0,
        )
        if sum(current[k] for k in PARTS) != current["old"] * (1-other["old"]):
            raise ValueError("Another legal choice unexpectedly tied the original price")


PARTS = ("old_vs_cheaper", "old_vs_dearer", "old_vs_failure")
METRICS = ("old", "component", *PARTS)
WEIGHTS = (-3, -1, 1, 3)


def grouped(pairs):
    out = dict(n=len(pairs))
    for arm in ARMS:
        out[arm] = {k: sum(pair[arm][k] for pair in pairs) for k in pairs[0][arm]}
    p, f = (out[a] for a in ARMS)
    both = sum(joint(pair) for pair in pairs)
    out.update(joint=both, neither=len(pairs)-both-p["only"]-f["only"],
               joint_ties=both-p["lower"]-f["lower"],
               paid_gap=p["joint_work"]-f["joint_work"] if both else None)
    return out


def trend(series):
    totals = list(map(sum, zip(*series, strict=True)))
    slopes = [sum(x*y for x, y in zip(row, WEIGHTS, strict=True)) for row in series]
    return dict(totals=totals, adjacent=[b-a for a, b in zip(totals, totals[1:])],
                relative_to_ten=[v-totals[0] for v in totals], n=len(series),
                numerator=sum(slopes), denominator=10*len(series),
                positive=sum(s > 0 for s in slopes), tied=slopes.count(0), negative=sum(s < 0 for s in slopes))


def difference(pair, metric):
    return pair["procedure"][metric] - pair["facts"][metric]


def contrasts(data, changed, metric):
    def values(split):
        return [[difference(panel[w, changed, split], metric) for w in OPEN] for panel in data]
    flat, split = values(False), values(True)
    interaction = [[b-a for a, b in zip(r, s, strict=True)] for r, s in zip(flat, split, strict=True)]
    return dict(changed=changed, metric=metric, flat=trend(flat), split=trend(split),
                split_minus_flat=trend(interaction))


def summarize(plan, report):
    data = panels(plan, report)
    n = len(data)
    if not n:
        return dict(estimate=False, admissions=0, pairs=0, directional=None)
    for panel in data:
        for pair in panel.values():
            add_comparisons(pair)
    trends = [contrasts(data, c, metric) for c in (True, False) for metric in METRICS]
    main = trends[0]["flat"]
    directional = (n >= 2 and main["positive"] >= 2 and main["numerator"] > 0
                   and min(main["adjacent"]) >= 0 and max(main["adjacent"]) > 0 and main["totals"][-1] > 0)
    discordant = sum(any(difference(panel[w, True, s], "old") for w in OPEN for s in (False, True))
                     for panel in data)
    cells = [dict(width=w, changed=c, split=s, **grouped([p[w, c, s] for p in data]))
             for w, c, s in d.CELLS]
    totals = [dict(changed=c, split=s, **grouped([p[w, c, s] for p in data for w in OPEN]))
              for c in (False, True) for s in (False, True)]
    return dict(estimate=True, admissions=n, pairs=n*len(d.CELLS), directional=directional,
                discordant_histories=discordant, stop_same_endpoint=discordant < 2,
                cells=cells, open_totals=totals, trends=trends)
