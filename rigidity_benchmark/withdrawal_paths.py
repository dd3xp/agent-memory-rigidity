"""Decompose the v17 policy differences into disjoint, observable decision points."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from .runner import load, save

from .semantic_design import CONTRACT, RECIPE
from .withdrawal_design import PHYSICAL, REPAIRS
from .withdrawal_policy import POLICIES, contrast, rejected
from .withdrawal_replay import reconstruct


def first_attempt(edge, recipe):
    """Use the first executed operation, even when another one later delivers."""
    for event in edge["result"]["trace"]:
        if event["status"] == "materialized":
            return dict(order="right" if event["action"][1] == recipe else "wrong",
                        method=event["action"][0], workspace=event["state"]["workspace"])
    return dict(order="none", method=None, workspace=None)


def path(row, episode):
    if row["folder"] != episode["folder"]:
        raise ValueError("Different assignment")
    recipe = RECIPE[CONTRACT[PHYSICAL[row["current"]]]]
    branches = episode["branches"]
    x = dict(row)
    for arm in ("note", "bare"):
        if arm in branches:
            edge = branches[arm]["second"]
            x[arm+"_attempt"] = first_attempt(edge, recipe)
        else:
            x[arm+"_attempt"] = None
    x.update(stage="unexposed", followup={}, feasible=None)
    if "note" not in branches:
        if len({tuple(sorted(row[p].items())) for p in POLICIES}) != 1:
            raise ValueError("Policy disagreement before exposure")
        return x
    b = branches["note"]
    parent = b["second"]["result"]
    if not b["finals"]:
        x["stage"] = "early_delivery" if parent["exact"] else "early_failure"
        return x
    if bool(row["trigger"]) != rejected(parent["trace"]):
        raise ValueError("Trigger mismatch")
    x["stage"] = "rejected" if row["trigger"] else "continued"
    reference = b["finals"]["withdraw"]["state"]["minimum"]
    x["feasible"] = reference is not None
    for arm in REPAIRS:
        edge = b["finals"][arm]
        if edge["state"]["minimum"] != reference:
            raise ValueError("Different repair opportunity")
        op = first_attempt(edge, recipe)
        r = edge["result"]
        reads = [event for event in r["trace"] if event["status"] == "read"]
        origin = parent["workspace"]
        route = ("no_operation" if op["workspace"] is None else
                 "new_start" if origin is None else
                 "other" if op["workspace"] != origin else "same")
        if reference and r["exact"] and r["additional_work"] < reference["additional_work"]:
            raise ValueError("Delivered below the feasible suffix bound")
        if not reference and r["exact"]:
            raise ValueError("Delivery missing from the task graph")
        x["followup"][arm] = op | dict(route=route, reads=len(reads),
                other_read=bool(origin and any(a["state"]["workspace"] != origin for a in reads)),
                additional_work=r["additional_work"], delivered=int(r["exact"]),
                excess_if_delivered=r["additional_work"]-reference["additional_work"] if r["exact"] else None)
    return x


def partition(rows):
    """Differences in untriggered paths cannot count as gains from withdrawal on rejection."""
    stages = Counter(r["stage"] for r in rows)
    triggered = [r for r in rows if r["stage"] == "rejected"]
    others = [r for r in rows if r["stage"] == "continued"]
    result = dict(n=len(rows), stages=dict(stages))
    for other, relevant in (("always", triggered), ("once", others)):
        full = contrast(rows, "gate", other)
        active = contrast(relevant, "gate", other)
        if any(full[k] != active[k] for k in ("wins", "losses", "net", "work")):
            raise ValueError("A policy difference leaked into an identical branch")
        result["gate_minus_"+other] = full | {"opportunities": active["n"]}
    for p in POLICIES:
        result[p] = dict(delivered=sum(r[p]["delivered"] for r in rows),
                         work=sum(r[p]["work"] for r in rows))
    return result


def followup(rows):
    out = dict(n=len(rows), feasible=sum(r["feasible"] for r in rows))
    for arm in REPAIRS:
        selected = [r["followup"][arm] for r in rows]
        successful = [x for x in selected if x["delivered"]]
        out[arm] = dict(
            first_order=dict(Counter(x["order"] for x in selected)),
            route_by_order=dict(Counter(x["route"]+"/"+x["order"] for x in selected)),
            delivered_by_order=dict(Counter(x["order"] for x in successful)),
            switched_workspace_reads=sum(x["other_read"] for x in selected),
            total_reads=sum(x["reads"] for x in selected),
            delivered=len(successful),
            additional_work=sum(x["additional_work"] for x in selected),
            delivered_excess_work=sum(x["excess_if_delivered"] for x in successful))
    return out


def breakdown(assigned, episodes):
    paths = [path(r, e) for r, e in zip(assigned, episodes, strict=True)]
    out = {}
    for condition in ("stable", "changed"):
        chosen = [r for r in paths if r["changed"] == (condition == "changed")]
        offered = [r for r in chosen if r["exposure"] == "offered"]
        pairs = [(r["bare_attempt"], r["note_attempt"]) for r in offered]
        wrong = [(a, b) for a, b in pairs if a["order"] == "right" and b["order"] == "wrong"]
        data = partition(chosen)
        data.update(
            immediate_n=len(offered),
            immediate={k: sum(r["immediate"][k] for r in offered) for k in ("bare", "note")},
            order_bare_to_note=dict(Counter(a["order"]+"/"+b["order"] for a, b in pairs)),
            right_to_wrong_same_workspace=sum(a["workspace"] == b["workspace"] for a, b in wrong),
            after_rejection=followup([r for r in chosen if r["stage"] == "rejected"]),
            other_unfinished=followup([r for r in chosen if r["stage"] == "continued"]))
        for key in ("block", "learned", "current"):
            data[key] = {str(k): partition([r for r in chosen if r[key] == k])
                         for k in sorted({r[key] for r in chosen})}
        data["menus"] = {f"{p}/{w}": partition([r for r in chosen if r["panel"] == p and r["level"] == w])
                         for p, w in sorted({(r["panel"], r["level"]) for r in chosen})}
        for key in ("final_order", "exposure_order"):
            def first(e):
                return e[key][0] if key == "exposure_order" else next(v for v in e[key] if v in REPAIRS)
            order = {e["folder"]: first(e) for e in episodes}
            data[key] = {k: partition([r for r in chosen if order[r["folder"]] == k])
                         for k in sorted(set(order.values()))}
        out[condition] = data
    return out


def export(release, output):
    """Require the public action checks before exporting any policy numbers."""
    report = load(release/"result.json")
    rows, stats = reconstruct(report, load(release/"graphs.json"), load(release/"cross-plan.json"),
                              load(release/"model-decisions.json"))
    groups = breakdown(rows, report["episodes"])
    cases = [path(row, episode) for row, episode in zip(rows, report["episodes"], strict=True)]
    output.mkdir(parents=True, exist_ok=False)
    save(output/"scores.json", stats)
    save(output/"strata.json", groups)
    save(output/"assignments.json", cases)
    return stats["primary"]


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(export(args.release, args.output))
