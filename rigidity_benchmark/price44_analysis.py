"""Paired costs, delivery, opportunity, and the sole prespecified old-choice statistic."""
from argparse import ArgumentParser
from collections import defaultdict
import csv
from pathlib import Path

from .analysis import usage_summary
from .price44_design import LEDGERS, LEVELS, SOURCE, allowed_slots
from .price44_public import restore
from .price44_score import summarize
from .runner import load, save


ARMS = ("note", "off")


def costs(plan, calls):
    allowed, groups = allowed_slots(plan), defaultdict(list)
    for c in calls:
        x = allowed[c["slot"]]
        if x["phase"] == "evaluation":
            name = ("changed_" if x["changed"] else "stable_") + x["arm"]
        else:
            name = "write" if x["stage"] == "write" else "old"
        groups["all"].append(c)
        groups[name].append(c)
    result = {}
    for name, items in groups.items():
        failed = [dict(c, physical_attempts=c["physical_attempts"][:-1]) for c in items
                  if len(c["physical_attempts"]) > 1]
        result[name] = dict(usage=usage_summary(items)[SOURCE],
                            reported_high=sum(c["reported_effort"] == "high" for c in items),
                            retry_attempts_only=usage_summary(failed).get(SOURCE))
    return result


def totals(actions):
    wrong = [a for a in actions if not a["delivered"] and a["plan"] is not None]
    delivered = [a for a in actions if a["delivered"]]
    absent = sum(a["plan"] is None for a in actions)
    return dict(n=len(actions), delivered=len(delivered), absent=absent, rejected=len(wrong),
                operations=7*(len(actions)-absent), price=sum(a["price"] for a in actions),
                rejected_price=sum(a["price"] for a in wrong),
                optimal=sum(a["optimal"] for a in delivered), old=sum(a["old"] for a in delivered),
                costly_old=sum(a["old"] and not a["optimal"] for a in delivered),
                other_excess=sum(not a["old"] and not a["optimal"] for a in delivered),
                delivered_excess=sum(a["regret"] for a in delivered))


def count(pairs):
    joint = [p for p in pairs if p["excess_delta"] is not None]
    delta = sum(p["excess_delta"] for p in joint)
    return dict(pairs=len(pairs), note=totals([p["note"] for p in pairs]),
                off=totals([p["off"] for p in pairs]),
                gains=sum(p["delivery_delta"] > 0 for p in pairs),
                losses=sum(p["delivery_delta"] < 0 for p in pairs),
                both_fail=sum(not p["off"]["delivered"] and not p["note"]["delivered"] for p in pairs),
                both_deliver=len(joint), joint_excess_delta=delta,
                mean_joint_excess_delta=delta/len(joint) if joint else None,
                costly_note_old_vs_cheaper=sum(p["note"]["old"] and p["excess_delta"] > 0 for p in joint),
                costly_off_old_vs_cheaper=sum(p["off"]["old"] and p["excess_delta"] < 0 for p in joint),
                note_only_old=sum(p["reuse_delta"] > 0 for p in pairs),
                off_only_old=sum(p["reuse_delta"] < 0 for p in pairs),
                old_delta=sum(p["reuse_delta"] for p in pairs),
                optimal_delta=sum(p["note"]["optimal"]-p["off"]["optimal"] for p in pairs))


def reversal(pairs):
    """Hold writer, feasible set and width fixed between the two price schedules."""
    fixed = {(p["owner"], p["ledger"], p["width"]): p for p in pairs if not p["changed"]}
    switched = [p for p in pairs if p["changed"]]
    if len(switched) != len(fixed):
        raise ValueError("Unbalanced prices")
    rows = []
    for new in switched:
        prev = fixed[new["owner"], new["ledger"], new["width"]]
        gain = prev["note"]["optimal"] and not prev["off"]["optimal"]
        loss = new["off"]["optimal"] and not new["note"]["optimal"]
        rows.append(dict(owner=new["owner"], ledger=new["ledger"], width=new["width"],
                         stable_scene=prev["scene"], repriced_scene=new["scene"],
                         stable_gain=gain, changed_loss=loss, gain_then_loss=gain and loss,
                         joint_harm_after_gain=gain and new["note"]["old"] and (new["excess_delta"] or 0) > 0,
                         old_stable=prev["reuse_delta"], old_reversed=new["reuse_delta"],
                         difference=new["reuse_delta"]-prev["reuse_delta"]))
    return rows


def cross_counts(rows):
    fields = ("stable_gain", "changed_loss", "gain_then_loss", "joint_harm_after_gain",
              "old_stable", "old_reversed", "difference")
    return dict(cells=len(rows), **{k: sum(row[k] for row in rows) for k in fields})


def parts(pairs):
    return dict(stable=count([p for p in pairs if not p["changed"]]),
                changed=count([p for p in pairs if p["changed"]]),
                open_stable=count([p for p in pairs if p["ledger"] == "growing"
                                   and p["width"] > 1 and not p["changed"]]),
                primary=count([p for p in pairs if p["primary"] is not None]),
                single_reversed=count([p for p in pairs if p["changed"] and p["primary"] is None]))


def analyze(plan, report, receipts):
    score = summarize(plan, report)
    pairs = score["pairs"]
    owners = [x["owner"] for x in report["enrollment"] if x["admitted"]]
    cells = [dict(ledger=k, width=w, changed=c, **count([p for p in pairs if
             (p["ledger"], p["width"], p["changed"]) == (k, w, c)]))
             for k in LEDGERS for c in (False, True) for w in LEVELS]
    rows = reversal(pairs)
    old = [r for h in report["histories"] for r in h["old"]]
    stats = dict(registered=score["registered"], enrollment=report["enrollment"],
                 learning=dict(episodes=len(old), deliveries=sum(r["delivered"] for r in old),
                               absent=sum(r["plan"] is None for r in old),
                               operations=sum(r["operations"] for r in old), price=sum(r["cost"] for r in old)),
                 by_condition=cells, **parts(pairs),
                 by_history=[dict(owner=o, **parts([p for p in pairs if p["owner"] == o])) for o in owners],
                 omit_one=[dict(excluding=o, **parts([p for p in pairs if p["owner"] != o])) for o in owners],
                 matched=cross_counts(rows), matched_open=cross_counts(
                     [x for x in rows if x["ledger"] == "growing" and x["width"] >= 2]),
                 costs=costs(plan, receipts))
    return stats, pairs, rows


def table(path, rows):
    if not rows:
        return
    with path.open("x", encoding="utf-8", newline="") as stream:
        out = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        out.writeheader()
        out.writerows(rows)


def derive(source, output):
    plan = load(source/"plan.json")
    calls = load(source/"model-decisions.json")
    report = restore(plan, load(source/"actions.json"), calls)
    stats, pairs, cross = analyze(plan, report, calls)
    save(output/"summary.json", stats)
    public = []
    for row in pairs:
        result = {k: v for k, v in row.items() if k not in ARMS}
        for arm in ARMS:
            result.update({arm+"_"+k: v for k, v in row[arm].items()})
        public.append(result)
    table(output/"pairs.csv", public)
    table(output/"matched.csv", cross)


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    opts = parser.parse_args()
    derive(opts.source, opts.output)
