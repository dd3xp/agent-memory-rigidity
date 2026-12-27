"""Reconstruct price, delivery and graph position independently of tool execution."""
from functools import lru_cache
from itertools import product
import json

from research.build_reuse import canonical
from . import pick52_design as d
from .pick52_request import valid_note, valid_pick


ARMS = ("procedure", "facts")
OPEN = d.WIDTHS[1:]
WIDE = d.WIDTHS[2:]


@lru_cache(maxsize=180)
def graph(encoded, origin):
    spec = json.loads(encoded)
    options = spec["options"]
    costs = {}
    for rows in product(*(options[name] for name in d.GROUPS)):
        plan = tuple(x[0] for x in rows)
        if abs(sum(x[1] for x in rows)) <= spec["max_abs_error"]:
            costs[plan] = sum(x[2] for x in rows)
    reached = {origin}
    frontier = [origin]
    for here in frontier:
        for plan in costs:
            if plan not in reached and sum(a != b for a, b in zip(plan, here, strict=True)) == 1:
                frontier.append(plan)
                reached.add(plan)
    if origin not in costs or len(reached) != (8 if len(costs) > 1 else 1):
        raise ValueError("Wrong original component")
    return costs, reached


def verify(g, spec, action, width):
    origin = tuple(d.encode(g, d.OLD)[k] for k in d.GROUPS)
    costs, reached = graph(canonical(spec), origin)
    if len(costs) != width:
        raise ValueError("Wrong displayed width")
    choice, status = action["choices"], action["status"]
    if choice is None:
        if status not in ("invalid", "blocked", "output_limit"):
            raise ValueError("Missing choices")
        pick, deviation, paid = None, None, 0
    else:
        if not valid_pick(choice) or status != "submitted":
            raise ValueError("Invalid action")
        pick = tuple(choice[k] for k in d.GROUPS)
        sets = [{code: (v, fee) for code, v, fee in spec["options"][name]} for name in d.GROUPS]
        selected = [a[key] for a, key in zip(sets, pick, strict=True)]
        deviation, paid = map(sum, zip(*selected))
    valid = pick in costs
    expected = dict(choices=choice, error=deviation, cost=paid, accepted=valid, status=status)
    if canonical(action) != canonical(expected) or valid and paid != costs[pick]:
        raise ValueError("Reconstructed action differs")
    best = min(costs.values())
    return dict(old=int(pick == origin), delivered=int(valid), optimal=int(valid and paid == best),
                remote=int(valid and pick not in reached), local_other=int(valid and pick in reached and pick != origin),
                remote_optimal=int(valid and pick not in reached and paid == best),
                rejected=int(not valid and pick is not None), absent=int(pick is None),
                failure_work=paid if not valid else 0, delivered_work=paid if valid else 0,
                excess=paid-best if valid else 0)


def admissions(plan, histories):
    outcome = []
    for g, h in zip(plan["schedule"], histories, strict=True):
        if g["owner"] != h["owner"] or len(h["practice"]) != 2:
            raise ValueError("Practice mismatch")
        wins = sum(verify(g, j, r, 1)["delivered"] for j, r in zip(g["old"], h["practice"], strict=True))
        if h["note"] is not None and not valid_note(dict(workflow=h["note"])):
            raise ValueError("Bad memory record")
        outcome.append(dict(owner=g["owner"], wins=wins, valid=bool(h["note"]), admitted=bool(wins and h["note"])))
    return outcome


def panels(plan, report):
    d.allowed_slots(plan)
    entries = admissions(plan, report["histories"])
    if report["study"] != d.STUDY or canonical(report["enrollment"]) != canonical(entries):
        raise ValueError("Changed enrollment")
    stream = iter(report["rows"])
    arms = d.assign(plan, report["allocation"])
    data = []
    for g, e in zip(plan["schedule"], entries, strict=True):
        if not e["admitted"]:
            continue
        panel = {}
        for x in g["sequence"]:
            row = next(stream, {})
            arm = arms[x["slot"]]
            if canonical({k: v for k, v in row.items() if k != "outcome"}) != canonical(
                    dict(**x, owner=g["owner"], arm=arm)):
                raise ValueError("Changed exposure")
            key = x["width"], x["changed"], x["many"]
            panel.setdefault(key, {})[arm] = verify(g, d.job(g, x), row["outcome"], x["width"])
        if set(panel) != set(d.CELLS) or any(set(r) != set(ARMS) for r in panel.values()):
            raise ValueError("Incomplete panel")
        data.append(panel)
    if len(report["rows"]) != len(data)*2*len(d.CELLS):
        raise ValueError("Surplus decisions")
    return data


def joint(pair):
    return all(pair[a]["delivered"] for a in ARMS)


def cell(data, w, c, m):
    pairs = [p[w, c, m] for p in data]
    both = [x for x in pairs if joint(x)]
    paid = sum(x["procedure"]["delivered_work"]-x["facts"]["delivered_work"] for x in both)
    out = dict(width=w, changed=c, many=m, n=len(pairs), joint=len(both), paid_gap=paid if both else None)
    for a, b in (ARMS, ARMS[::-1]):
        out[a] = {k: sum(p[a][k] for p in pairs) for k in pairs[0][a]}
        out[a].update(old_vs_cheaper=sum(p[a]["old"] and p[a]["delivered_work"] > p[b]["delivered_work"]
                                         for p in both),
                      old_vs_failure=sum(p[a]["old"] and not p[b]["delivered"] for p in pairs))
    return out


def contrast(data, c, m):
    diffs = [[p[w, c, m]["procedure"]["old"]-p[w, c, m]["facts"]["old"] for w in OPEN] for p in data]
    totals = list(map(sum, zip(*diffs)))
    slopes = [sum(x*y for x, y in zip(r, (-3, -1, 1, 3), strict=True)) for r in diffs]
    return dict(changed=c, many=m, totals=totals, adjacent=[b-a for a, b in zip(totals, totals[1:])],
                n=len(data), numerator=sum(slopes), denominator=10*len(data),
                positive=sum(s > 0 for s in slopes), tied=slopes.count(0), negative=sum(s < 0 for s in slopes))


def summarize(plan, report):
    data = panels(plan, report)
    n = len(data)
    if not n:
        return dict(estimate=False, gate=None, admissions=0, pairs=0)
    matched = [sum(joint(p[w, True, m]) for w in OPEN for m in (False, True)) for p in data]
    reach = [{a: sum(p[w, True, m][a]["remote"] for w in WIDE for m in (False, True)) for a in ARMS}
             for p in data]
    coverage = sum(all(r.values()) for r in reach)
    shifts = {a: sum(p[w, True, True][a]["remote_optimal"]-p[w, True, False][a]["remote_optimal"]
                     for p in data for w in WIDE) for a in ARMS}
    return dict(estimate=True, admissions=n, pairs=len(d.CELLS)*n, matched=sum(matched),
                matched_denominator=len(OPEN)*2*n, remote=sum(sum(r.values()) for r in reach),
                remote_denominator=len(WIDE)*4*n, coverage=coverage,
                gate=n >= 2 and sum(matched) >= 4*n and coverage >= 2,
                history_counts=[dict(matched=a, remote_by_arm=b) for a, b in zip(matched, reach, strict=True)],
                shifts=shifts, difference=shifts["procedure"]-shifts["facts"],
                cells=[cell(data, *x) for x in d.CELLS],
                slopes=[contrast(data, c, m) for c, m in product((False, True), repeat=2)])
