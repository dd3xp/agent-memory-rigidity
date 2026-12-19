"""Regenerate all v14 statistics and public row-level witnesses without model access."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
import csv

from .persistence_design import ARMS, MENU
from .persistence_replay import reconstruct
from .persistence_score import (
    CURRENT, economic_cost, final_pair, match, observation, repair_summary, sensitivity, subset, totals, width,
)
from .runner import load, save
from .semantic_design import RECIPE


def learning(report):
    histories = report["histories"]
    def summarize(items):
        old = [v for h in items for v in h["old_tasks"]]
        return dict(histories=len(items), accepted=sum(h["write"]["accepted"] for h in items),
                    tasks=len(old), delivered=sum(t["exact"] for t in old),
                    perfect=sum(all(t["exact"] for t in h["old_tasks"]) for h in items),
                    delivered_by_task=[sum(h["old_tasks"][i]["exact"] for h in items) for i in (0, 1)])
    return summarize(histories) | {"by_rule": {rule: summarize(subset(histories, "learned", rule)) for rule in CURRENT}}


def snapshot(rows):
    return dict(assigned=len(rows), used=sum(r["used"] for r in rows),
                gates=dict(Counter(r["reason"] for r in rows)),
                outcomes={a: totals(rows, a) for a in ARMS}, contrasts={a: match(rows, a) for a in ARMS[1:]})


def analyze(report, graphs):
    correct = {c["folder"]: RECIPE[c["contract"]] for c in graphs["evaluation"]}
    rows, pairs = [], []
    for e in report["episodes"]:
        r = {k: e[k] for k in ("block", "current", "panel", "level", "folder", "blind_fallback")}
        r.update(source=e["inspection"]["source"], used=e["inspection"]["used"],
                 reason=e["recovery"]["reason"], missing=" ".join(e["inspection"]["missing"]))
        for arm, branch in e["branches"].items():
            r[arm] = observation(branch, arm, correct[e["folder"]])
        if e["recovery"]["pair"]:
            pairs.append(final_pair(e))
        rows.append(r)
    active = [r for r in rows if r["source"] == "eligible"]
    effects = {}
    for arm in ARMS[1:]:
        by_rule = {a: width(subset(active, "current", a), arm) for a in CURRENT}
        valid = all(v["complete_blocks"] for v in by_rule.values())
        effects[arm] = dict(by_current=by_rule,
                            crossover=all(v["crossover"] for v in by_rule.values()) if valid else None)
    summary = dict(study=report["study"], decisions=report["decision_calls"],
                   physical=report["physical_model_requests"], usage=report["usage"],
                   usage_by_phase=report["usage_by_phase"], work=economic_cost(report),
                   acquisition=learning(report), assigned=len(rows), blind_blocks=report["inspection_blocks"],
                   excluded=dict(Counter(r["reason"] for r in rows if r["reason"] != "eligible")),
                   fallback=snapshot([r for r in rows if r["blind_fallback"] and r["source"] != "eligible"]),
                   inspected=snapshot(active),
                   by_current={a: snapshot(subset(active, "current", a)) for a in CURRENT},
                   raw_menus={a: {p+str(k): snapshot([r for r in rows if r["current"] == a
                                                      and r["panel"] == p and r["level"] == k])
                                  for p, k in MENU} for a in CURRENT},
                   primary=repair_summary(pairs), sensitivity=sensitivity(pairs), widths=effects)
    flat = []
    for r in rows:
        record = {k: v for k, v in r.items() if k not in ARMS}
        for arm in ARMS:
            record.update({arm+"_"+k: v for k, v in r.get(arm, {}).items()})
        flat.append(record)
    return summary, flat, pairs


def table(path, rows, base):
    names = list(dict.fromkeys([*base, *(k for r in rows for k in r)]))
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=names, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def export(root, dest):
    report = load(root/"result.json")
    graphs = load(root/"graphs.json")
    reconstruct(report, graphs, load(root/"cross-plan.json"), load(root/"model-decisions.json"))
    summary, rows, pairs = analyze(report, graphs)
    dest.mkdir(parents=True, exist_ok=False)
    save(dest/"summary.json", summary)
    table(dest/"assignments.csv", rows, ["folder", "block", "current", "level", "panel"])
    table(dest/"recovery.csv", pairs, ["folder", "block", "current", "level", "panel", "withdraw", "keep"])
    return summary


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    primary = export(args.release, args.output)["primary"]
    print(primary)
