"""Score final product identities for prespecified receipt and note contrasts."""
from collections import defaultdict

from research.build_reuse import canonical
from .symmetric40_design import ARMS, STUDY, check_plan, lessons, world_of
from .diversity_state import sites
from .competing_score import randomization
from .symmetric_repair import decompose, released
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
    submitted = released(result, w)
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
    _, _, a, b = w.writers
    route = {None: "absent", i: "repeat" if edits else "direct", a: "A", b: "B", w.target: "target"}[actual]
    if submitted != actual or result["minimum"] != 12288:
        raise ValueError("Unconfirmed submission or shortest cost")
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
    cells = []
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
            if set(items) != set(ARMS):
                raise ValueError("Missing decision in quartet")
            change = decompose(world, *(items[k]["submitted"] for k in ARMS))
            cells.append(dict(panel=world.panel, width=world.width, target=world.target,
                              incumbent=world.incumbent, outcomes=items, change=change))
    end = object()
    if next(rows, end) is not end or len(cells) != 16 * len(eligible):
        raise ValueError("Unmatched position or incomplete comparison")
    primary = randomization(c["change"]["score"] for c in cells) if cells else None
    return dict(eligible=len(eligible), cells=cells, registered=primary)
