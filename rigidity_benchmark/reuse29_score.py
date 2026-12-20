"""Paired inference for evidence-guided reuse. Count every eligible four-position unit."""
from collections import defaultdict

from research.build_reuse import canonical
from .diversity_state import sites
from .reuse29_design import ARMS, STUDY, check_plan, lessons, world_of
from .selective_graph import EDITS, redact
from .selective_reuse_control import CHANGED, ReuseGraph, adaptive
from .selective_score import exact
from .split_control import edit_mask
from .split_release import PAIRS


def cohort(plan, rows):
    if ([r["owner"] for r in rows] != [h.owner for h in lessons()]
            or any(type(r["owner"]) is not int or type(r["note"]) is not bool or type(r["deliveries"]) is not int
                   or r["deliveries"] not in range(3) or r["staged"] is not bool(r["deliveries"] and r["note"])
                   for r in rows)):
        raise ValueError("Inconsistent enrollment")
    return [r["owner"] for r in rows if r["staged"]]


def test(deltas):
    values = list(deltas)
    if any(type(d) is not int or d not in (-1, 0, 1) for d in values):
        raise ValueError("Expected integer paired differences")
    r = exact(values)
    n, net, p = r["n"], r["net_facts_minus_note"], r["two_sided_p"]
    return dict(n=n, net=net, rate=net/n if n else None, facts_only=r["gains"], note_only=r["losses"],
                ties=r["ties"], discordant=n-r["ties"], two_sided_p=p,
                supports_harm=r["supports_harm"], supports_benefit=bool(net < 0 and p <= .05))


def score_item(group, row):
    w = world_of(group["owner"], row)
    graph = ReuseGraph(sites(group["menu_seed"], w.width, w.rotation), w)
    result = graph.evaluate(row["outcome"]["terminal"], redact(row["commands"]))
    graph.distance.cache_clear()
    if canonical(result) != canonical(row["outcome"]):
        raise ValueError("Action sequence does not explain outcome")
    path = result["path"]
    submitted = bool(path and path[-1]["action"] == "publish")
    latest = 0
    edited = []
    for step in path:
        if step["status"] in ("reset", "read"):
            latest = None
        if step["status"] == "materialized":
            latest = EDITS.index(step["edit"])
            edited.append(step["edit"])
    actual = None
    if submitted and latest is not None:
        actual, = [i for i, pair in enumerate(PAIRS) if edit_mask(PAIRS[w.source], pair) == EDITS[latest]]
    delivered = actual is not None and (actual ^ w.target) & ~w.free == 0
    if delivered != result["delivered"] or result["minimum"] != (0 if w.valid else 12288):
        raise ValueError("Unconfirmed result or shortest cost")
    if actual is None:
        route = "empty_publish" if submitted else "unfinished"
    elif not edited:
        route = "direct"
    elif actual == w.source:
        route = "rebuilt_old"
    elif actual == w.target:
        route = "rebuilt_current"
    else:
        route = "rebuilt_other"
    return dict(slot=row["slot"], terminal=result["terminal"], route=route, delivered=delivered,
                efficient=result["efficient"], work=result["work"], minimum=result["minimum"],
                submitted=actual, edits=edited, steps=len(path))


def summarize(plan, report):
    check_plan(plan)
    enrollment = report["enrollment"]
    eligible = cohort(plan, enrollment["rows"])
    if (report["study"] != STUDY or enrollment["blocks"] != eligible
            or enrollment["counts"]["eligible"] != len(eligible)):
        raise ValueError("Inconsistent eligibility")
    comparisons, controls = [], []
    rows = iter(report["rows"])
    for group in plan["schedule"]:
        owner = group["owner"]
        if owner not in eligible:
            continue
        units = defaultdict(dict)
        for item in group["sequence"]:
            row = next(rows, None)
            if (not row or row["group"] != group["name"]
                    or canonical({k: row[k] for k in item}) != canonical(item)):
                raise ValueError("Missing, reordered or foreign decision")
            w = world_of(owner, row)
            units[item["window"]].setdefault(w.kind, {})[item["arm"]] = score_item(group, row)
        for window, outcomes in units.items():
            first = next(v for v in group["sequence"] if v["window"] == window)
            meta = {k: first[k] for k in ("window", "width", "source", "target", "rotation")}
            info = dict(owner=owner, **meta, arm_first=first["arm"], world_first=first["kind"], **outcomes)
            if set(outcomes) == set(CHANGED):
                if list(outcomes["tolerated"]) != list(outcomes["critical"]):
                    raise ValueError("Unpaired memory order")
                scores = {arm: adaptive(*(outcomes[k][arm] for k in CHANGED)) for arm in ARMS}
                comparisons.append(dict(**info, joint=scores, delta=scores["facts"]-scores["note"]))
            elif list(outcomes) in (["stable"], ["double"]):
                controls.append(dict(**info, free=first["free"]))
            else:
                raise ValueError("Unpaired check")
    end = object()
    if next(rows, end) is not end or len(comparisons) != 4*len(eligible) or len(controls) != len(comparisons):
        raise ValueError("Unmatched position or incomplete unit")
    return dict(eligible=len(eligible), mirrors=comparisons, controls=controls,
                registered=test(r["delta"] for r in comparisons))
