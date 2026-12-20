"""Single registered comparison on actual publications, conditional on enrollment."""
from .diversity_design import OWNERS, STUDY, VIEWS, check_plan
from .incumbent_score import exact
from .selective_graph import METHODS
from .selective_score import classify


def label(row):
    out = row["outcome"]
    info = classify(row)
    path = out["path"]
    submitted = out["submitted"]
    if (out["minimum"] != 12288 or info["delivered"] != (submitted == row["goal"])
            or out["goal"] != row["goal"]):
        raise ValueError("Inconsistent state or delivery")
    method = None
    if submitted is not None:
        if (len(path) < 4 or path[-1]["action"] != "publish" or path[-2]["status"] != "materialized"
                or path[-2]["edit"] != submitted or path[-2]["action"] not in METHODS):
            raise ValueError("Missing final computation")
        method = path[-2]["action"]
    different = method is not None and method != METHODS[0]
    obsolete = submitted == "neither" and row["goal"] != "neither"
    return dict(**info, final_method=method, different=different, obsolete=obsolete,
                submitted=submitted, partial=row["goal"] == "both" and submitted in ("east", "west"))


def randomization(pairs):
    result = exact([r["delta"] for r in pairs])
    result["note_only"] = result.pop("note_failed_direct")
    result["facts_only"] = result.pop("facts_failed_direct")
    result["supports_increase"] = result.pop("supports_direct_loss")
    result["both"] = sum(r["note"]["obsolete"] and r["facts"]["obsolete"] for r in pairs)
    result["neither"] = result.pop("no_contribution") - result["both"]
    result["difference"] = result["net"]/len(pairs) if pairs else None
    return result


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
    changed, stable, rows = [], [], iter(report["rows"])
    for group in plan["schedule"]:
        if group["owner"] not in eligible:
            continue
        cells = {}
        for item in group["sequence"]:
            row = next(rows, None)
            if (not row or row["group"] != group["name"] or any(row[k] != v for k, v in item.items())):
                raise ValueError("Missing, changed or reordered slot")
            pair = cells.setdefault((item["goal"], item["width"]), {})
            pair[item["arm"]] = label(row)
        for (goal, width), pair in cells.items():
            if set(pair) != set(VIEWS):
                raise ValueError("Missing presentation")
            if width == 1 and any(z["different"] for z in pair.values()):
                raise ValueError("Impossible alternative")
            delta = int(pair["note"]["obsolete"]) - int(pair["facts"]["obsolete"])
            record = dict(owner=group["owner"], width=width, goal=goal,
                          first_view=next(iter(pair)), delta=delta, **pair)
            (stable if goal == "neither" else changed).append(record)
    end = object()
    n = len(eligible)
    if next(rows, end) is not end or len(changed) != 12*n or len(stable) != 4*n:
        raise ValueError("Truncated or padded study")
    return dict(eligible=n, registered=randomization(changed), changed=changed, stable=stable)
