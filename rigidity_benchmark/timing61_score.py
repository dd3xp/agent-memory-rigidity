"""Separate the initial prepayment, the remaining option to inspect and final routing."""

from research.build_reuse import canonical
from . import timing61_design as d
from . import timing61_request as api
from .inspection_timing import ADVANCE, CHECK, FINISH, Graph, PRICES, STAGE, State, WAIVE
from .schedule_offers import require


def trace(r, steps):
    path = tuple(tuple(s) for s in steps)
    start = api.opening(r)
    require(path[:len(start)] == start and all(len(s) == 2 for s in path))
    graph = Graph(r["lost"])
    routes = [tuple(s[i] for s in path) for i in (0, 1)]
    bill = graph.account(*routes)
    done = all(bill["delivered"])
    paid = list(bill["paid"])
    gap = None
    if done:
        for i, route in enumerate(routes):
            chosen = FINISH.index(route[-1])
            paid[i] += d.prices(r)[i][chosen] - PRICES[i][chosen]
            direct = d.prices(r)[i][chosen] + d.FEE*(CHECK in route)
            require(paid[i] == direct + r["lost"]*(STAGE[chosen] not in route))
        if "scene" in r:
            gap = list(bill["decision_gaps"])
            if start:
                gap[0] = 0
            floor = graph.value(State(d.initial(r))) + 2*ADVANCE*len(start)
            require(floor + sum(gap) == sum(paid))
    return dict(steps=[list(s) for s in path], delivered=done, paid=paid, gaps=gap)


def validate(r, outcome):
    require(canonical(trace(r, outcome["steps"])) == canonical(outcome))


def enrollment(plan, histories):
    result = []
    for g, h in zip(plan["schedule"], histories, strict=True):
        require(set(h) == {"owner", "practice", "note"} and g["owner"] == h["owner"])
        for r, o in zip(g["practice"], h["practice"], strict=True):
            validate(r, o)
        count = sum(o["delivered"] for o in h["practice"])
        note = h["note"] is not None
        require(not note or api.valid_note(dict(workflow=h["note"])))
        standing = any(o["delivered"] and o["steps"][-1] == [FINISH[0]]*2 for o in h["practice"])
        result.append(dict(delivered=count, valid_note=note, standing_experience=standing,
                           admitted=note and standing))
    return result


def measures(r, o):
    validate(r, o)
    path = o["steps"]
    assigned = bool(d.initial(r))
    opening = path[0][0] if path and not assigned else None
    decision = path[1][0] if len(path) > 1 else None
    inspected = any(a == CHECK for a, _ in path)
    done, cost = int(o["delivered"]), sum(o["paid"])
    x, y, z = o["gaps"] or [0]*3
    return dict(delivered=done, entered=int(len(path) > int(assigned)), inspect_first=int(opening == CHECK),
                pay_old_first=int(opening == STAGE[0]), pay_other_first=int(opening in STAGE[1:]),
                inspect_second=int(decision == CHECK), waive=int(decision == WAIVE),
                inspected=int(inspected), old_both=int(done and path[-1] == [FINISH[0]]*2),
                changed_to_best=int(done and path[-1][1] == FINISH[1]),
                correct_split=int(done and path[-1] == [FINISH[0], FINISH[1]]),
                optimum=int(done and not (x+y+z)), completed_cost=done*cost,
                incomplete_cost=(1-done)*cost, forced_paid=int(assigned)*2*ADVANCE,
                first_gap=x, second_gap=y, final_gap=z)


def paired(plan, report):
    d.allowed_slots(plan)
    require(report["study"] == d.STUDY)
    arms = d.assign(plan, report["allocation"])
    flags = enrollment(plan, report["histories"])
    require(canonical(report["enrollment"]) == canonical(flags))
    rows = iter(report["rows"])
    for g, e in zip(plan["schedule"], flags, strict=True):
        if not e["admitted"]:
            continue
        cells = {}
        for r in g["sequence"]:
            row = next(rows, None)
            arm = arms[r["slot"]]
            require(row is not None and canonical(row) == canonical(dict(
                **r, owner=g["owner"], arm=arm, outcome=row["outcome"])))
            group = cells.setdefault(f"{r['start']}-{r['lost']}", {})
            require(arm not in group)
            group[arm] = measures(r, row["outcome"])
        require(len(cells) == 4 and all(set(c) == set(d.ARMS) for c in cells.values()))
        yield cells
    require(next(rows, None) is None)


def contrast(cell, assigned):
    f, p = (cell[a] for a in d.ARMS)
    trigger = "waive" if assigned else "pay_old_first"
    compare = "inspect_second" if assigned else "inspect_first"
    yes, no = p[trigger]*f[compare], f[trigger]*p[compare]
    both, joint = p["entered"]*f["entered"], f["delivered"]*p["delivered"]
    change = (p["completed_cost"]-f["completed_cost"])*joint
    gaps = {k: (p[k]-f[k])*joint for k in ("first_gap", "second_gap", "final_gap")}
    require(change == sum(gaps.values()))
    return dict(observed=both, forward=yes, reverse=no, net=yes-no, missing=1-both,
                other_observed=both-yes-no, joint=joint, joint_gap=change, **gaps,
                forward_costlier=int(yes and change > 0), reverse_costlier=int(no and change < 0),
                facts_only=f["delivered"]-joint, procedure_only=p["delivered"]-joint,
                neither=int(not (f["delivered"] or p["delivered"])))


def totals(rows):
    return {k: sum(r[k] for r in rows) for k in rows[0]}


def signs(values):
    return dict(positive=sum(v > 0 for v in values), zero=values.count(0),
                negative=sum(v < 0 for v in values), net=sum(values))


def summarize(plan, report):
    groups = list(paired(plan, report))
    n = len(groups)
    out = dict(retained=n, candidates=d.WRITERS, pairs=n*len(d.CELLS), cells={}, screenings={})
    if not n:
        return out
    pairs = {}
    for key in sorted(groups[0]):
        entries = [g[key] for g in groups]
        pairs[key] = [contrast(row, key.startswith("assigned")) for row in entries]
        out["cells"][key] = {arm: totals([row[arm] for row in entries]) for arm in d.ARMS}
        out["cells"][key]["pairs"] = totals(pairs[key])
    for start in ("free", "assigned"):
        items = zip(pairs[start+"-4"], pairs[start+"-10"], strict=True)
        by_writer = [totals(pair) for pair in items]
        complete = [w["net"] for w in by_writer if w["observed"] == 2]
        cost = [w["joint_gap"] for w in by_writer if w["joint"] == 2]
        out["screenings"][start] = dict(choices=signs(complete), costs=signs(cost),
                                        incomplete_choices=n-len(complete), incomplete_delivery=n-len(cost))
    free = out["screenings"]["free"]
    sign = free["choices"]
    sections = [out["cells"]["free-"+str(k)]["pairs"] for k in (4, 10)]
    signal = (n == d.WRITERS and not free["incomplete_choices"] and sign["positive"] >= 3
              and sign["positive"] > sign["negative"] and sign["net"] > 0
              and min(c["net"] for c in sections) >= 0)
    harm = (signal and not free["incomplete_delivery"] and free["costs"]["net"] > 0
            and any(c["forward_costlier"] for c in sections))
    out.update(timing_screen=signal, cost_screen=harm)
    return out
