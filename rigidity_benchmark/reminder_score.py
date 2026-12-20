"""Exact sign flips of W and D at the two residual positions given the F position."""
from .incumbent_score import direct, exact
from .reminder_design import ARMS, OWNERS, STUDY, check_plan
from .selective_score import classify


def contrast(outcomes):
    d, w = outcomes["record"], outcomes["note"]
    return int(w["direct"] and d["delivered"]) - int(d["direct"] and w["delivered"])


def randomization(deltas):
    stats = exact(deltas)
    stats["record_failed_direct"] = stats.pop("facts_failed_direct")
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
            outcome = {arm: dict(**classify(pair[arm]), direct=direct(pair[arm])) for arm in ARMS}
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

def balance(plan, ledger):
    """Token balance is a check on interpretation only. It cannot remove a triplet."""
    allowed = {i["slot"]: (g["owner"], g["name"], i["goal"], i["arm"])
               for g in plan["schedule"] for i in g["sequence"]}
    inputs = {}
    for c in ledger:
        if c["slot"] in allowed:
            h, group, goal, arm = allowed[c["slot"]]
            triplet = inputs.setdefault((h, group, goal), {})
            if arm in triplet:
                raise ValueError("Duplicate slot")
            triplet[arm] = c["physical_attempts"][-1]["usage"].get("input_tokens")
    deltas = []
    for (h, group, goal), t in sorted(inputs.items()):
        if set(t) != set(ARMS):
            raise ValueError("Incomplete triplet")
        ok = all(type(x) is int and x > 0 for x in t.values())
        w = t["note"] - t["facts"] if ok else None
        d = t["record"] - t["facts"] if ok else None
        deltas.append(dict(owner=h, group=group, goal=goal, note=w, record=d,
                           gap=d-w if ok else None))
    usable = [r for r in deltas if r["note"] is not None and min(r["note"], r["record"]) > 0]
    base = sum(r["note"] for r in usable)
    absolute = sum(abs(r["gap"]) for r in usable)
    signed = sum(r["gap"] for r in usable)
    close = sum(4*abs(r["gap"]) <= r["note"] for r in usable)
    passed = bool(base and len(usable) == len(deltas) and 20*absolute <= 3*base
                  and 10*abs(signed) <= base and 10*close >= 9*len(deltas))
    return dict(passed=passed, triplets=len(deltas), usable=len(usable), within_quarter=close,
                absolute_error=absolute/base if base else None, signed_error=signed/base if base else None,
                increments=deltas)
