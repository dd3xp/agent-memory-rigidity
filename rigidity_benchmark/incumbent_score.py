"""Paired outcome on changed tasks. Direct submission must meet a successful sibling."""
from collections import Counter
from math import comb

from .incumbent_design import ARMS, OWNERS, STUDY, check_plan
from .selective_score import classify


def direct(row):
    path = row["outcome"]["path"]
    submitted = len(path) == 1 and path[0]["action"] == "publish"
    if submitted != (row["commands"] == ["publish"]):
        raise ValueError("Claimed and executed actions differ")
    if submitted and (path[0]["status"] != ("published" if row["goal"] == "neither" else "rejected")
                      or path[0]["cost"] != 0):
        raise ValueError("Incorrect outcome for unchanged product")
    return submitted


def discordance(facts, note):
    if (facts["arm"] != "facts" or note["arm"] != "note" or facts["goal"] != note["goal"]
            or facts["goal"] not in ("east", "west") or facts["group"] != note["group"]):
        raise ValueError("Require one actual change under both exposures")
    yes, no = classify(facts), classify(note)
    return int(direct(note) and yes["delivered"]) - int(direct(facts) and no["delivered"])


def exact(deltas):
    if any(type(x) is not int or x not in (-1, 0, 1) for x in deltas):
        raise ValueError("Expected one signed contribution per pair")
    n = len(deltas)
    counts = Counter(deltas)
    m = counts[1] + counts[-1]
    gap = sum(deltas)
    tail = sum(comb(m, k) for k in range(m+1) if abs(m-2*k) >= abs(gap))
    p = tail/(1 << m) if n else None
    return dict(n=n, note_failed_direct=counts[1], facts_failed_direct=counts[-1],
                no_contribution=counts[0], net=gap, two_sided_p=p,
                supports_direct_loss=bool(gap > 0 and p <= .05))


def summarize(plan, report):
    check_plan(plan)
    sources = report["enrollment"]["rows"]
    if (report["study"] != STUDY or [r["owner"] for r in sources] != list(range(1, OWNERS+1))
            or any(type(r["note"]) is not bool or type(r["deliveries"]) is not int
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
            outcome = {arm: dict(**classify(pair[arm]), direct=direct(pair[arm])) for arm in ARMS}
            record = dict(group=group["name"], owner=group["owner"], width=group["width"],
                          goal=goal, **outcome)
            if goal == "neither":
                stable.append(record)
            else:
                record["delta"] = discordance(pair["facts"], pair["note"])
                matched.append(record)
    end = object()
    if (next(rows, end) is not end or len(matched) != 8*len(eligible) or len(stable) != 4*len(eligible)):
        raise ValueError("Truncated or padded study")
    return dict(eligible=len(eligible), registered=exact([r["delta"] for r in matched]),
                changed=matched, stable=stable)
