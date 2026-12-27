"""Costs starting at the first action under agent control, and within-author contrasts."""

from functools import cache

from research.build_reuse import canonical
from . import advance62_design as d
from . import assigned_advance as graph
from .advance62_request import opening, prefixes
from .inspection_timing import ADVANCE, CHECK, FEE, FINISH, WAIVE
from .schedule_offers import require
from .timing61_score import contrast, enrollment, signs, totals

DIRECTIONS = ("forward", "reverse", "same", "missing")


@cache
def floors(mode, paid, lost):
    actions = graph.continuation(graph.menu(mode), lost, paid)
    return {a: b["best"] for a, b in actions.items()}


def trace(r, steps):
    path = tuple(tuple(s) for s in steps)
    require(1 <= len(path) <= 3 and path[:1] == opening(r))
    require(path[:2] in tuple(prefixes(r)))
    inspect = len(path) >= 2 and path[1][0] == CHECK
    paid = [ADVANCE + FEE*inspect]*2
    done = len(path) == 3
    gap = final = None
    if len(path) >= 2:
        values = floors(r["menu"], r["paid"], r["lost"])
        attainable = values[path[1][0]]
        gap = attainable - min(values.values())
        if done:
            require(len(path[2]) == 2 and all(v in FINISH for v in path[2]))
            choices = tuple(FINISH.index(v) for v in path[2])
            paid = list(graph.charge(graph.menu(r["menu"]), r["lost"], r["paid"], inspect, choices))
            final = sum(paid) - attainable
            require(final >= 0 and gap + final == sum(paid) - min(values.values()))
    return dict(steps=[list(s) for s in path], delivered=done, paid=paid,
                decision_loss=gap, routing_loss=final)


def measures(r, outcome):
    require(canonical(trace(r, outcome["steps"])) == canonical(outcome))
    steps = outcome["steps"]
    action = steps[1][0] if len(steps) >= 2 else None
    done, bill = int(outcome["delivered"]), sum(outcome["paid"])
    gap, last = outcome["decision_loss"], outcome["routing_loss"]
    same = done and steps[2] == [FINISH[r["paid"]]]*2
    return dict(delivered=done, entered=int(action is not None), inspect_second=int(action == CHECK),
                waive=int(action == WAIVE), next_optimal=int(gap == 0), optimum=int(done and gap+last == 0),
                kept_both=int(same), used_old_both=int(done and steps[2] == [FINISH[0]]*2),
                completed_cost=bill*done, incomplete_cost=bill*(1-done), forced_paid=2*ADVANCE,
                first_gap=0, second_gap=gap or 0, final_gap=last or 0)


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
            cell = cells.setdefault(r["cell"], {})
            require(arm not in cell)
            cell[arm] = measures(r, row["outcome"])
        require(cells.keys() == d.CELLS.keys() and all(set(c) == set(d.ARMS) for c in cells.values()))
        yield cells
    require(next(rows, None) is None)


def direction(pair):
    for key in ("forward", "reverse", "missing"):
        if pair[key]:
            return key
    return "same"


def twin(left, right):
    matrix = {a: dict.fromkeys(DIRECTIONS, 0) for a in DIRECTIONS}
    actions, bills = [], []
    for b, c in zip(left, right, strict=True):
        matrix[direction(b)][direction(c)] += 1
        if b["observed"] and c["observed"]:
            actions.append(b["net"] - c["net"])
        if b["joint"] and c["joint"]:
            bills.append(b["joint_gap"] - c["joint_gap"])
    return dict(directions=matrix, signed_B_minus_C=signs(actions), joint_cost_B_minus_C=signs(bills),
                missing_decisions=len(left)-len(actions), missing_bills=len(left)-len(bills))


def screens(cells, twins):
    a = cells["A4"]["pairs"]
    effort = twins["4"]
    replicated = a["joint"] == d.WRITERS and a["net"] >= 3 and a["joint_gap"] > 0
    specific = (replicated and not effort["missing_decisions"] and cells["B4"]["pairs"]["net"] > 0
                and effort["signed_B_minus_C"]["net"] > 0)
    return dict(replication=replicated, practiced_specific=specific)


def summarize(plan, report):
    groups = list(paired(plan, report))
    n = len(groups)
    out = dict(retained=n, candidates=d.WRITERS, pairs=n*len(d.CELLS), cells={}, twins={},
               screens=dict(replication=False, practiced_specific=False))
    if not n:
        return out
    pairs = {}
    for key in d.CELLS:
        rows = [g[key] for g in groups]
        pairs[key] = [contrast(row, True) for row in rows]
        sides = {arm: totals([row[arm] for row in rows]) for arm in d.ARMS}
        out["cells"][key] = dict(**sides, pairs=totals(pairs[key]),
                                 joint_signs=signs([t["joint_gap"] for t in pairs[key] if t["joint"]]))
    for loss in ("4", "10"):
        out["twins"][loss] = twin(pairs["B"+loss], pairs["C"+loss])
    out["screens"] = screens(out["cells"], out["twins"])
    return out
