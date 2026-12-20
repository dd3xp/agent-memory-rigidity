"""A reference fixed at the learning method under both producer assignments."""
from .incumbent_score import exact
from .producer_design import OWNERS, STUDY, VIEWS, arms, check_plan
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
                wrong_switch=different and obsolete)


def randomization(deltas):
    result = exact(deltas)
    result["a_only"] = result.pop("note_failed_direct")
    result["b_only"] = result.pop("facts_failed_direct")
    result["supports_increase"] = result.pop("supports_direct_loss")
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
    changed, stable, single, rows = [], [], [], iter(report["rows"])
    for group in plan["schedule"]:
        if group["owner"] not in eligible:
            continue
        cells = {}
        for item in group["sequence"]:
            row = next(rows, None)
            if (not row or row["group"] != group["name"] or any(row[k] != v for k,v in item.items())):
                raise ValueError("Missing, changed or reordered slot")
            cells.setdefault(item["goal"], {})[item["arm"]] = label(row)
        for goal, pair in cells.items():
            if set(pair) != set(arms(group["width"])):
                raise ValueError("Missing presentation or producer")
            base = dict(group=group["name"], owner=group["owner"], width=group["width"], goal=goal)
            if group["width"] == 1:
                if any(z["different"] for z in pair.values()):
                    raise ValueError("Impossible alternative")
                single.append(dict(**base, **pair))
                continue
            for view in VIEWS:
                a, b = pair[view+"_a"], pair[view+"_b"]
                record = dict(**base, view=view, a=a, b=b,
                              delta=int(a["wrong_switch"])-int(b["wrong_switch"]))
                (stable if goal == "neither" else changed).append(record)
    end = object()
    n = len(eligible)
    if (next(rows, end) is not end or len(changed) != 8*n or len(stable) != 4*n or len(single) != 3*n):
        raise ValueError("Truncated or padded study")
    return dict(eligible=n, registered=randomization([r["delta"] for r in changed]),
                changed=changed, stable=stable, single=single)
