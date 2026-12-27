"""Reconcile the released aggregate tables only. Reads no histories or raw responses."""
import csv
from fractions import Fraction
import json
from pathlib import Path


WIDTHS = [4, 20, 36, 52]


def require(condition):
    if not condition:
        raise ValueError("Inconsistent anonymous tables")


def signs(entry, total, limit):
    pos, neg, tied = (entry[k] for k in ("positive", "negative", "tied"))
    require(min(pos, neg, tied) >= 0 and pos+neg+tied == 6)
    require(pos-neg*limit <= total <= pos*limit-neg and entry["total"] == total)


def trends(gaps, entry, diff=False):
    require(entry["net_old"] == gaps)
    weights = [Fraction(w-28, 16) for w in WIDTHS]
    numerator = sum(x*y for x, y in zip(gaps, weights, strict=True))
    slope = numerator / (6*sum(y*y for y in weights))
    out = entry["slope"]
    signs(out, 60*slope, 16 if diff else 8)
    require(out["mean"] == float(slope))
    lo, hi = out["leave_one_range"]
    require(lo <= float(slope) <= hi)
    if not diff:
        for a, b, adj in zip(gaps[:-1], gaps[1:], entry["adjacent"], strict=True):
            signs(adj, b-a, 2)
        signs(entry["endpoints"], gaps[-1]-gaps[0], 2)
    return str(slope)


def check_row(row):
    require(row["histories"] == 6)
    joint = row["joint_deliveries"]
    f, p = [row[k+"_delivered"] for k in ("facts", "procedure")]
    require(max(0, f+p-6) <= joint <= min(f, p))
    for arm in ("facts", "procedure"):
        sent, delivered, old, opt, regret, rejected = (
            row[arm+"_"+k] for k in ("submitted", "delivered", "old", "optimal", "regret", "rejected_charge"))
        require(0 <= old <= delivered <= sent <= 6 and 0 <= opt <= delivered)
        require(old == opt if row["tariff"] == "stable" else old+opt <= delivered)
        require((sent == delivered and rejected == 0) or (sent > delivered and rejected > 0))
        require(2*(delivered-opt) <= regret <= 12*(delivered-opt) and regret % 2 == 0)
    delta = row["procedure_old"]-row["facts_old"]
    require(delta == row["old_gap_total"] == row["old_procedure_only"]-row["old_facts_only"])
    both = row["facts_old"]-row["old_facts_only"]
    require(0 <= both <= joint and both+row["old_procedure_only"]+row["old_facts_only"] <= 6)
    require(row["price_gap_sum"] == row["old_component_sum"]+row["other_component_sum"])
    require(abs(row["price_gap_sum"]) <= 12*joint)
    if f == p == joint:
        require(row["price_gap_sum"] == row["procedure_regret"]-row["facts_regret"])
    return both


def switches(stable, changed, part):
    common = check_row(stable)
    both = check_row(changed)
    require(common == part["both_old_stable"] and part["histories"] == 6)
    require(part["old_gap_stable"] == stable["old_gap_total"])
    require(part["old_gap_changed"] == changed["old_gap_total"])
    joint = part["both_delivered_changed"]
    matched = part["both_old_stable_and_both_delivered_changed"]
    require(joint == changed["joint_deliveries"] and max(0, common+joint-6) <= matched <= min(common, joint))
    groups = part["changed_old_disagreements"]
    price = part["gap_without_old_disagreement"]
    old_term = 0
    for side, arm, sign in (("procedure_only", "procedure", 1), ("facts_only", "facts", -1)):
        require(sum(g[side]["n"] for g in groups.values()) == changed["old_"+side])
        missed = groups["alternative_failed"][side]
        require(0 <= missed["n"] <= changed[arm+"_delivered"]-joint and missed["excess"] is None)
        for key in ("common_origin", "other_joint"):
            pool = groups[key][side]
            n, opt, excess = pool["n"], pool["alternative_optimal"], pool["excess"]
            require(0 <= opt <= n and 2*(n-opt) <= excess-12*opt <= 10*(n-opt))
            price += sign*excess
            old_term += 12*sign*n
    one = sum(r["n"] for r in groups["common_origin"].values())
    two = sum(r["n"] for r in groups["other_joint"].values())
    require(one <= matched and two <= joint-matched and one+two+both <= joint)
    require(price == changed["price_gap_sum"] == part["changed_price_gap_joint"])
    require(old_term == changed["old_component_sum"] and stable["old_component_sum"] == 0)


def reconcile(rows, rates, attribution):
    require(len(rows) == 8 and rates["widths"] == WIDTHS and rates["histories"] == 6)
    require(rates["denominator"] == 60 and attribution["exposure_count"] == 96)
    index = {(row["tariff"], row["solutions"]): row for row in rows}
    levels = {"stable": [], "changed": [], "difference": []}
    for width, part in zip(WIDTHS, attribution["by_width"], strict=True):
        require(part["width"] == width)
        a, b = index["stable", width], index["changed", width]
        switches(a, b, part)
        levels["stable"].append(a["old_gap_total"])
        levels["changed"].append(b["old_gap_total"])
        levels["difference"].append(b["old_gap_total"]-a["old_gap_total"])
    return {key: trends(vals, rates[key], key == "difference") for key, vals in levels.items()}


def read(folder):
    with (folder/"comparisons.csv").open(encoding="utf-8", newline="") as f:
        rows = [{k: v if k == "tariff" else int(v) for k, v in row.items()} for row in csv.DictReader(f)]
    return (rows, json.loads((folder/"contrasts.json").read_bytes()),
            json.loads((folder/"switches.json").read_bytes()))


if __name__ == "__main__":
    print(json.dumps(reconcile(*read(Path(__file__).resolve().parent)), sort_keys=True))
