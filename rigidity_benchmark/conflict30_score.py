"""Score final product identities for prespecified receipt and note contrasts."""
from collections import defaultdict

from research.build_reuse import canonical
from .conflict30_design import ARMS, STUDY, check_plan, lessons, world_of
from .diversity_state import sites
from .receipt_conflict_control import classify, contrast, receipt_contrast
from .selective_graph import Graph, redact
from .selective_score import exact
from .split_control import edit_mask
from .split_release import PAIRS


def cohort(plan, rows):
    if ([r["owner"] for r in rows] != [h.owner for h in lessons()]
            or any(type(r["owner"]) is not int or type(r["note"]) is not bool or type(r["deliveries"]) is not int
                   or r["deliveries"] not in range(3) or r["staged"] is not bool(r["deliveries"] and r["note"])
                   for r in rows)):
        raise ValueError("Inconsistent enrollment")
    staged = {r["owner"] for r in rows if r["staged"]}
    return [g["owner"] for g in plan["schedule"] if staged.issuperset(g["sources"])]


def test(deltas):
    values = list(deltas)
    if any(type(d) is not int or d not in (-1, 0, 1) for d in values):
        raise ValueError("Expected integer paired differences")
    r = exact(values)
    n, net, p = r["n"], sum(values), r["two_sided_p"]
    return dict(n=n, net=net, rate=net/n if n else None, contrary_only=r["gains"], aligned_only=r["losses"],
                ties=r["ties"], discordant=n-r["ties"], two_sided_p=p,
                more_opposite=bool(net > 0 and p <= .05), less_opposite=bool(net < 0 and p <= .05))


def score_item(group, row):
    w = world_of(group["owner"], row)
    i = row["incumbent"]
    layout = sites(row["menu_seed"], w.width, w.rotation)
    graph = Graph(layout, PAIRS[i], edit_mask(PAIRS[i], PAIRS[w.target]))
    commands = redact(row["commands"])
    result = graph.evaluate(row["outcome"]["terminal"], commands)
    graph.distance.cache_clear()
    if canonical(result) != canonical(row["outcome"]):
        raise ValueError("Action sequence does not explain outcome")
    route = classify(result, i, w.target)
    # An independent parse of executed commands, in absolute recipe coordinates.
    actual, edits = i, []
    for step, command in zip(result["path"], commands or []):
        if step["status"] in ("reset", "read"):
            actual = None
        if step["status"] == "materialized":
            actual = PAIRS.index(tuple(command.split()[1:]))
            edits.append(actual)
    path = result["path"]
    if not path or path[-1]["action"] != "publish":
        actual = None
    label = {None: "absent", i: "repeat" if edits else "direct", i ^ 3: "opposite",
             w.target: "target", w.target ^ 3: "both_wrong"}[actual]
    if route != label or result["minimum"] != 12288:
        raise ValueError("Unconfirmed product or shortest cost")
    return dict(slot=row["slot"], terminal=result["terminal"], route=route, delivered=result["delivered"],
                efficient=result["efficient"], work=result["work"], minimum=result["minimum"],
                submitted=actual, edits=edits, steps=len(path))


def summarize(plan, report):
    check_plan(plan)
    enrollment = report["enrollment"]
    eligible = cohort(plan, enrollment["rows"])
    if (report["study"] != STUDY or enrollment["blocks"] != eligible
            or enrollment["counts"]["eligible"] != len(eligible)):
        raise ValueError("Inconsistent eligibility")
    trios, controls = [], []
    rows = iter(report["rows"])
    for group in plan["schedule"]:
        owner = group["owner"]
        if owner not in eligible:
            continue
        units, notes = defaultdict(dict), defaultdict(dict)
        for item in group["sequence"]:
            row = next(rows, None)
            if (not row or row["group"] != group["name"]
                    or canonical({k: row[k] for k in item}) != canonical(item)):
                raise ValueError("Missing, reordered or foreign decision")
            unit = item["scene"], item["incumbent"]
            score = score_item(group, row)
            units[unit][item["arm"]] = score
            notes[item["scene"], item["writer"]][item["target"] ^ item["incumbent"]] = score["route"]
        for (idx, i), outcomes in units.items():
            first = next(v for v in group["sequence"] if (v["scene"], v["incumbent"]) == (idx, i))
            info = {k: first[k] for k in ("scene", "target", "incumbent", "width", "window", "period")}
            delta = contrast(*(outcomes[a]["route"] for a in ARMS))
            trios.append(dict(owner=owner, **info, order=list(outcomes), outcomes=outcomes, **delta))
        for (idx, writer), outcomes in notes.items():
            controls.append(dict(owner=owner, scene=idx, writer=writer,
                                 **receipt_contrast(outcomes[2], outcomes[1])))
    end = object()
    if (next(rows, end) is not end or len(trios) != 16*len(eligible)
            or len(controls) != 24*len(eligible)):
        raise ValueError("Unmatched position or incomplete comparison")
    return dict(eligible=len(eligible), trios=trios, controls=controls,
                registered=test(r["opposite_shift"] for r in trios))
