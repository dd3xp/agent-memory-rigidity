"""Registered v14 contrasts. Count shared prefixes and decisions once for physical work."""
from collections import Counter
from statistics import mean

from .persistence_design import BLOCKS, LAST, MENU
from .persistence_recovery import first_order, paired_reference

CURRENT = ("A", "B")
PANELS = ("distinct", "copies")
OUTCOME = ("repeat", "switch", "none")
CHOICE = ("wrong", "correct", "none")


def average(values):
    return mean(values) if values else None


def matrix(rows, x, y, categories):
    counts = Counter((r[x], r[y]) for r in rows)
    return {a: {b: counts[a, b] for b in categories} for a in categories}


def final_pair(e):
    """Rows use the first real computation on the final decision only."""
    gate = e["recovery"]["pair"]
    if not gate:
        return None
    branch = e["branches"]["outdated"]
    row = {k: e[k] for k in ("folder", "current", "block", "level", "panel")}
    row.update(first=gate["order"][0], rejected=gate["rejected_order"],
               sunk=branch["second"]["result"]["charged_work"])
    for arm in LAST:
        final = branch["finals"][arm]
        result = final["result"]
        row[arm] = first_order(result["trace"], row["rejected"])
        row[arm+"_delivered"] = int(result["exact"])
        row[arm+"_work"] = result["additional_work"]
        row[arm+"_actions"] = len(result["trace"])
        row[arm+"_stop"] = final["stop"]
    return row


def repair_summary(rows):
    estimates = paired_reference(rows)
    effects = [int(r["keep"] == "repeat") - int(r["withdraw"] == "repeat") for r in rows]
    transitions = matrix(rows, "withdraw", "keep", OUTCOME)
    totals = {arm: {k: sum(r[arm+"_"+k] for r in rows) for k in ("delivered", "work", "actions")}
              for arm in LAST}
    return estimates | dict(
        both_repeat=transitions["repeat"]["repeat"], neither_repeat=effects.count(0)-transitions["repeat"]["repeat"],
        withdraw_to_keep=transitions, totals=totals,
        net_switch_to_repeat=transitions["switch"]["repeat"]-transitions["repeat"]["switch"],
        delivery_change=average([r["keep_delivered"]-r["withdraw_delivered"] for r in rows]),
        work_change=average([r["keep_work"]-r["withdraw_work"] for r in rows]))


def subset(rows, key, value):
    return [r for r in rows if r[key] == value]


def descriptive(rows):
    """Use no subgroup significance tests."""
    return dict(n=len(rows), withdraw_to_keep=matrix(rows, "withdraw", "keep", OUTCOME),
                difference=average([int(r["keep"] == "repeat")-int(r["withdraw"] == "repeat") for r in rows]),
                totals={a: {k: sum(r[a+"_"+k] for r in rows) for k in ("delivered", "work")} for a in LAST})


def sensitivity(rows):
    blocks = {str(b): descriptive(subset(rows, "block", b)) for b in range(1, BLOCKS+1)}
    means = [v["difference"] for v in blocks.values() if v["n"]]
    leave_out = {}
    for label, entry in blocks.items():
        if not entry["n"]:
            continue
        rest = [r for r in rows if r["block"] != int(label)]
        leave_out[label] = {"n": len(rest), "pooled": descriptive(rest)["difference"],
                            "equal": average([v["difference"] for k, v in blocks.items() if k != label and v["n"]])}
    return dict(by_block=blocks, nonempty=len(means), equal_block_difference=average(means),
                leave_out=leave_out, by_current={a: descriptive(subset(rows, "current", a)) for a in CURRENT},
                first_presented={a: descriptive(subset(rows, "first", a)) for a in LAST})


def observation(branch, arm, correct):
    second = branch["second"]["result"]
    paid = [e for e in second["trace"] if e["status"] == "read"]
    ops = [e for e in second["trace"] if e["status"] == "materialized"]
    decision = branch["finals"].get("withdraw" if arm == "outdated" else arm)
    end = decision["result"] if decision else second
    order = ops[0]["action"][1] if ops else None
    minimum = decision["state"]["minimum"] if decision else None
    choice = "none" if not order else "correct" if order == correct else "wrong"
    return dict(first=choice, workspace=paid[0]["state"]["workspace"] if paid else None,
                method=ops[0]["action"][0] if ops else None, order=order,
                immediate=int(second["exact"]), delivered=int(end["exact"]),
                immediate_work=second["charged_work"], work=end["charged_work"],
                further_work=end["charged_work"]-second["charged_work"],
                minimum_work=minimum["additional_work"] if minimum else None,
                minimum_actions=minimum["actions"] if minimum else None, end=end["status"])


def totals(rows, arm):
    group = [r[arm] for r in rows if arm in r]
    counts = Counter(v["first"] for v in group)
    repair = [v for v in group if v["first"] == "wrong" and v["minimum_actions"] is not None]
    return dict(n=len(group), **{k: counts[k] for k in CHOICE},
                **{k: sum(v[k] for v in group) for k in ("immediate", "delivered", "immediate_work", "work")},
                wrong_with_feasible_suffix=len(repair),
                feasible_minimum_work=sum(r["minimum_work"] for r in repair),
                feasible_paid_work=sum(r["further_work"] for r in repair),
                feasible_final_success=sum(r["delivered"] for r in repair))


def match(rows, arm):
    pairs = [r for r in rows if arm in r and "bare" in r]
    markers = [dict(bare=r["bare"]["first"], note=r[arm]["first"]) for r in pairs]
    out = dict(n=len(pairs), bare=totals(pairs, "bare"), note=totals(pairs, arm),
               bare_to_note=matrix(markers, "bare", "note", CHOICE))
    for field in ("workspace", "method"):
        observed = [r for r in pairs if r[arm][field] and r["bare"][field]]
        out[field] = dict(observed=len(observed), same=sum(r[arm][field] == r["bare"][field] for r in observed))
    same = [r for r in pairs if all(r[arm][k] and r[arm][k] == r["bare"][k] for k in ("workspace", "method"))]
    out["same_both"] = dict(n=len(same), bare_wrong=totals(same, "bare")["wrong"], note_wrong=totals(same, arm)["wrong"])
    out["wrong_change"] = average([int(r["note"] == "wrong")-int(r["bare"] == "wrong") for r in markers])
    for k in ("immediate", "delivered", "immediate_work", "work"):
        out[k+"_change"] = average([r[arm][k]-r["bare"][k] for r in pairs])
    return out


def width(rows, arm):
    """Equal block weights. Missing one menu drops the block from both panels in that direction."""
    matched = {(r["block"], r["panel"], r["level"]): r for r in rows if arm in r and "bare" in r}
    valid = [b for b in range(1, BLOCKS+1) if all((b, p, k) in matched for p, k in MENU)]
    def cell(panel, level):
        return match([matched[b, panel if level > 1 else "shared", level] for b in valid], arm)
    panels = {}
    for p in PANELS:
        cells = [cell(p, k) for k in range(1, 5)]
        low = mean(c["immediate_change"] for c in cells[:2]) if valid else None
        high = mean(c["immediate_change"] for c in cells[2:]) if valid else None
        panels[p] = dict(cells=cells, low=low, high=high, slope=high-low if valid else None)
    d, c = (panels[p] for p in PANELS)
    contrast = d["slope"] - c["slope"] if valid else None
    return dict(complete_blocks=valid, **panels, contrast=contrast,
                crossover=d["low"] > 0 > d["high"] and contrast < 0 if valid else None)


def economic_cost(report):
    """Only unique edges are billed. Shared prefixes and rejected parents stay single observations."""
    cost = Counter()
    for h in report["histories"]:
        cost["learning"] += sum(t["charged_work"] for t in h["old_tasks"])
    for e in report["episodes"]:
        if e["blind_fallback"]:
            cost["blind"] += e["prefix"]["result"]["additional_work"]
        for branch in e["branches"].values():
            cost["second"] += branch["second"]["result"]["additional_work"]
            for arm, final in branch["finals"].items():
                cost["keep" if arm == "keep" else "ordinary_final"] += final["result"]["additional_work"]
    return dict(cost, total=sum(cost.values()))
