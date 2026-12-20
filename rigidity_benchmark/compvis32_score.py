"""Score final product identities for prespecified visibility contrasts."""
from collections import defaultdict

from research.build_reuse import canonical
from .compvis32_design import ARMS, STUDY, check_plan, lessons, world_of
from .diversity_state import sites
from .receipt_conflict_control import classify
from .competing_visibility_outcomes import profile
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
    pairs, controls = [], []
    rows = iter(report["rows"])
    for group in plan["schedule"]:
        owner = group["owner"]
        if owner not in eligible:
            continue
        by_pair, by_world = defaultdict(dict), defaultdict(dict)
        for item in group["sequence"]:
            row = next(rows, None)
            if (not row or row["group"] != group["name"]
                    or canonical({k: row[k] for k in item}) != canonical(item)):
                raise ValueError("Missing, reordered or foreign decision")
            key = item["pair"]
            display = "shown" if item["visible"] else "withheld"
            score = score_item(group, row)
            by_pair[key][display] = score
            by_world[item["scene"], item["side"], display][item["arm"]] = score
            if item["offset"] == 1:
                if set(by_pair[key]) != {"shown", "withheld"}:
                    raise ValueError("Unbalanced visibility pair")
                info = {k: item[k] for k in ("scene", "side", "target", "incumbent", "width",
                                             "arm", "writer", "pair", "position", "window", "period")}
                pairs.append(dict(owner=owner, **info, shown_first=not item["visible"], **by_pair[key]))
        for (scene, side, display), outcomes in by_world.items():
            if set(outcomes) != set(ARMS):
                raise ValueError("Incomplete history comparison")
            controls.append(dict(owner=owner, scene=scene, side=side, display=display, outcomes=outcomes))
    end = object()
    if (next(rows, end) is not end or len(pairs) != 24*len(eligible)
            or len(controls) != 16*len(eligible)):
        raise ValueError("Unmatched position or incomplete comparison")
    # Both visibility labels switch together for the three histories of one goal.
    contrasts = []
    for j in range(0, len(controls), 2):
        a, b = controls[j:j+2]
        if (a["display"] == b["display"]
                or any(a[key] != b[key] for key in ("owner", "scene", "side"))):
            raise ValueError("Wrong block identity")
        frame = {block["display"]: {arm: r["route"] for arm, r in block["outcomes"].items()}
                 for block in (a, b)}
        contrasts.append((frame["shown"], frame["withheld"]))
    summary = profile(contrasts)
    return dict(eligible=len(eligible), pairs=pairs, controls=controls,
                registered=summary["primary"], display_summary=summary["displays"],
                stale_transitions=summary["stale_transitions"])
