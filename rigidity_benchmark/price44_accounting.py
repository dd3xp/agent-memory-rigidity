"""Descriptive decomposition of the primary signal. No additional tests or conditioning for inclusion."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from .price44_public import restore
from .price44_score import summarize
from .runner import load, save


def classify(plan):
    if not plan["delivered"]:
        return "failure"
    if plan["old"]:
        if plan["regret"] != 12:
            raise ValueError("Out of domain")
        return "old"
    if not 0 <= plan["regret"] < 12:
        raise ValueError("Alternative did not save anything")
    return "best" if plan["regret"] == 0 else "middle"


def breakdown(rows):
    """A signed return may be paired with a failed delivery or with a cheaper delivery."""
    cells = Counter()
    old_component = other_component = observed = 0
    for row in rows:
        if row["primary"] is None:
            raise ValueError("Include only open, repriced cells")
        n, b = row["note"], row["off"]
        cells[classify(n), classify(b)] += 1
        if n["delivered"] and b["delivered"]:
            old_component += 12*row["primary"]
            other_component += (0 if n["old"] else n["regret"])-(0 if b["old"] else b["regret"])
            observed += n["price"]-b["price"]
    classes = ("old", "best", "middle", "failure")
    joint_plus = sum(cells["old", other] for other in ("best", "middle"))
    joint_minus = sum(cells[other, "old"] for other in ("best", "middle"))
    protected = cells["old", "failure"]
    lost = cells["failure", "old"]
    signal = sum(p["primary"] for p in rows)
    if (signal != joint_plus-joint_minus+protected-lost or observed != old_component+other_component
            or old_component != 12*(joint_plus-joint_minus)):
        raise ValueError("Discrepancy in the decomposition")
    return dict(n=len(rows), signed_old=signal, old_vs_cheaper=joint_plus, cheaper_vs_old=joint_minus,
                old_vs_failed=protected, failed_vs_old=lost,
                note_by_off={a: {b: cells[a, b] for b in classes} for a in classes},
                joint=dict(n=sum(p["excess_delta"] is not None for p in rows), price_difference=observed,
                           old_contribution=old_component, other_contribution=other_component))


def decomposition(pairs):
    eligible = [x for x in pairs if x["primary"] is not None]
    order = sorted({x["owner"] for x in eligible})
    return dict(descriptive=True, orientation="workflow minus no history", overall=breakdown(eligible),
                widths=[dict(width=w, **breakdown([x for x in eligible if x["width"] == w]))
                        for w in range(2, 5)],
                histories=[dict(owner=o, **breakdown([x for x in eligible if x["owner"] == o]))
                           for o in order])


def derive(folder):
    plan = load(folder/"plan.json")
    public = restore(plan, load(folder/"actions.json"), load(folder/"model-decisions.json"))
    result = decomposition(summarize(plan, public)["pairs"])
    verify = load(folder/"analysis/summary.json")["primary"]
    overall = result["overall"]
    if (overall["signed_old"] != verify["old_delta"]
            or overall["joint"]["n"] != verify["both_deliver"]
            or overall["joint"]["price_difference"] != verify["joint_excess_delta"]):
        raise ValueError("Original comparison differs")
    return result


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, derive(args.source))
