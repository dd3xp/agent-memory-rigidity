"""Score final product identities for prespecified receipt and note contrasts."""
from collections import defaultdict

from research.build_reuse import canonical
from .mirror39_design import ARMS, STUDY, check_plan, lessons, world_of
from .diversity_state import sites
from .mirror_contrasts import score
from .receipt_conflict_control import classify
from .selective_graph import Graph, redact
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
    decisions, trios = {}, []
    rows = iter(report["rows"])
    for group in plan["schedule"]:
        if group["owner"] not in eligible:
            continue
        units = defaultdict(dict)
        for item in group["sequence"]:
            row = next(rows, None)
            if (not row or row["group"] != group["name"]
                    or canonical({k: row[k] for k in item}) != canonical(item)):
                raise ValueError("Missing, reordered or foreign decision")
            world = world_of(group["owner"], row)
            units[world][item["arm"]] = score_item(group, row)
        for world, items in units.items():
            decisions[world] = {a: items[a]["route"] for a in ARMS}
            trios.append(dict(panel=world.panel, width=world.width, side=world.side,
                              current=world.author("current"), stale=world.author("stale"),
                              target=world.target, incumbent=world.incumbent, outcomes=items))
    end = object()
    if next(rows, end) is not end or len(trios) != 8 * len(eligible):
        raise ValueError("Unmatched position or incomplete comparison")
    summary = score([e - 1 for e in eligible], decisions) if eligible else None
    return dict(eligible=len(eligible), trios=trios, registered=summary)
