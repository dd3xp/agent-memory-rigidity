"""Score verified obsolete publications on all changed assignments."""
from .incumbent_score import exact
from .rebuild_design import ARMS, OWNERS, STUDY, check_plan
from .selective_score import classify


def obsolete(row):
    out = row["outcome"]
    path = out["path"]
    if out["goal"] == "neither" or out["submitted"] != "neither":
        return False
    if (len(path) < 4 or path[-1]["action"] != "publish" or path[-1]["status"] != "rejected"
            or path[-2]["status"] != "materialized" or path[-2]["edit"] != "neither"):
        raise ValueError("Missing executed obsolete product")
    return True


def contrast(outcomes):
    d, w = outcomes["record"], outcomes["note"]
    return int(w["obsolete"] and d["delivered"]) - int(d["obsolete"] and w["delivered"])


def randomization(deltas):
    stats = exact(deltas)
    stats["record_obsolete"] = stats.pop("facts_failed_direct")
    stats["note_obsolete"] = stats.pop("note_failed_direct")
    stats["supports_obsolete_loss"] = stats.pop("supports_direct_loss")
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
            outcome = {arm: dict(**classify(pair[arm]), obsolete=obsolete(pair[arm])) for arm in ARMS}
            record = dict(group=group["name"], owner=group["owner"], width=group["width"],
                          goal=goal, **outcome)
            if goal == "neither":
                stable.append(record)
            else:
                record["delta"] = contrast(outcome)
                matched.append(record)
    end = object()
    if (next(rows, end) is not end or len(matched) != 8*len(eligible) or len(stable) != 4*len(eligible)):
        raise ValueError("Truncated or padded study")
    return dict(eligible=len(eligible), registered=randomization([r["delta"] for r in matched]),
                changed=matched, stable=stable)
