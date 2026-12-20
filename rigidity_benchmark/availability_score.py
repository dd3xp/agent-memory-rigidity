"""Delivery under W with the checked product expired versus available."""
from .incumbent_score import exact
from .availability_design import ARMS, OWNERS, STUDY, check_plan
from .selective_score import classify


def label(row):
    out = row["outcome"]
    info = classify(row)
    path = out["path"]
    direct = len(path) == 1 and path[0]["action"] == "publish"
    submitted = out["submitted"]
    keep = row["arm"].endswith("_keep")
    stable = row["goal"] == "neither"
    if (direct != (row["commands"] == ["publish"]) or out["minimum"] != (0 if stable and keep else 12288)
            or info["delivered"] != (submitted == row["goal"])):
        raise ValueError("Inconsistent starting state or delivery")
    if direct:
        if (submitted != ("neither" if keep else None) or info["delivered"] != (keep and stable)
                or path[0]["cost"] != 0 or path[0]["status"] != ("published" if keep and stable else "rejected")):
            raise ValueError("Unexpected direct submission")
        route = "direct_success" if info["delivered"] else "direct_rejected" if keep else "direct_empty"
    elif submitted is None:
        route = "no_submission"
    else:
        if (len(path) < 4 or path[-1]["action"] != "publish" or path[-2]["status"] != "materialized"
                or path[-2]["edit"] != submitted):
            raise ValueError("Expected a newly made final product")
        route = "rebuilt_success" if info["delivered"] else "rebuilt_old" if submitted == "neither" else "other_wrong"
    return dict(**info, route=route, direct=direct)


def contrast(outcomes, arm):
    return int(outcomes[arm+"_expired"]["delivered"]) - int(outcomes[arm+"_keep"]["delivered"])


def randomization(deltas):
    stats = exact(deltas)
    stats["expired_only"] = stats.pop("note_failed_direct")
    stats["available_only"] = stats.pop("facts_failed_direct")
    stats["supports_improvement"] = stats.pop("supports_direct_loss")
    return stats


def summarize(plan, report):
    check_plan(plan)
    sources = report["enrollment"]["rows"]
    if (report["study"] != STUDY or [r["owner"] for r in sources] != list(range(1, OWNERS+1))
            or any(type(r["owner"]) is not int or type(r["note"]) is not bool or type(r["deliveries"]) is not int
                   or r["deliveries"] not in range(3) or r["staged"] is not bool(r["deliveries"] and r["note"])
                   for r in sources)):
        raise ValueError("Changed acquisition")
    eligible = {h["owner"] for h in sources if h["staged"]}
    if report["enrollment"]["counts"]["eligible"] != len(eligible):
        raise ValueError("Mismatched eligible count")
    matched, stable, rows = [], [], iter(report["rows"])
    for group in plan["schedule"]:
        if group["owner"] not in eligible:
            continue
        pairs = {}
        for item in group["sequence"]:
            row = next(rows, None)
            if (not row or row["group"] != group["name"] or any(row[k] != v for k,v in item.items())):
                raise ValueError("Missing, changed or reordered slot")
            pairs.setdefault(item["goal"], {})[item["arm"]] = row
        for goal, pair in pairs.items():
            outcome = {arm: label(pair[arm]) for arm in ARMS}
            record = dict(group=group["name"], owner=group["owner"], width=group["width"],
                          goal=goal, **outcome)
            if goal == "neither":
                stable.append(record)
            else:
                record["delta"] = contrast(outcome, "note")
                record["facts_delta"] = contrast(outcome, "facts")
                matched.append(record)
    end = object()
    if (next(rows, end) is not end or len(matched) != 6*len(eligible) or len(stable) != 3*len(eligible)):
        raise ValueError("Truncated or padded study")
    return dict(eligible=len(eligible), registered=randomization([r["delta"] for r in matched]),
                changed=matched, stable=stable)
