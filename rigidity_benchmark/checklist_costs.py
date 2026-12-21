"""Exploratory cost decomposition after v38. No new model calls or hypothesis tests."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from statistics import median

from . import checklist37_public, checklist38_public
from .incumbent_public import TOKENS
from .reader_comparison import read_release
from .runner import load, save


def spent(cell, metric):
    """A missing charge prevents a full paired total, even after a successful retry."""
    value = [a["usage"][metric] for a in cell["physical_attempts"]]
    return sum(value) if value and None not in value else None


def identical(left, right):
    """Require delivered, matched actions and traversed edges, including the argument order."""
    x, y = left["outcome"], right["outcome"]
    return (x["delivered"] and y["delivered"] and left["commands"] == right["commands"]
            and x["path"] == y["path"] and x["work"] == y["work"])


def summaries(pairs):
    measures = {}
    for key in TOKENS:
        complete = [(r[key]["plain"], r[key]["checklist"]) for r in pairs
                    if None not in r[key].values()]
        diffs = [b-a for a, b in complete]
        a = sum(x for x, _ in complete)
        b = sum(y for _, y in complete)
        measures[key] = dict(complete=len(diffs), unknown_pairs=len(pairs)-len(diffs),
                             plain=a if diffs else None, checklist=b if diffs else None,
                             total_difference=b-a if diffs else None,
                             median_difference=median(diffs) if diffs else None,
                             fewer=sum(x < 0 for x in diffs), more=sum(x > 0 for x in diffs),
                             tied=diffs.count(0))
    return dict(pairs=len(pairs), **measures)


def contrast(pairs):
    if (len(pairs) != 32 or len({(p["writer"], p["changed"]) for p in pairs}) != 32
            or Counter(p["writer"] for p in pairs) != Counter({i: 2 for i in range(1, 17)})):
        raise ValueError("Incomplete paired stable and changed histories")
    same = [p for p in pairs if p["identical"]]
    delivered = [p for p in pairs if p["both_delivered"]]
    if any(p["work_difference"] for p in same) or len(same) > len(delivered):
        raise ValueError("Inconsistent cost on the same path")
    by = {}
    for key in ("width", "block", "changed", "checklist_first"):
        levels = sorted({p[key] for p in pairs})
        by[key] = {str(k): summaries([p for p in pairs if p[key] == k]) for k in levels}
    omitted = [summaries([p for p in pairs if p["block"] != k]) for k in range(1, 5)]
    return dict(all_pairs=summaries(pairs), both_delivered=summaries(delivered),
                identical_path=summaries(same), strata=by,
                leave_panel_out_reasoning=[t["reasoning_tokens"]["total_difference"] for t in omitted])


def evaluate(module, source):
    plan, rows, stats, _, _ = read_release(module, source)
    ledger = {r["slot"]: r for r in load(source/"model-decisions.json")}
    lookup = {r["slot"]: r for r in rows}
    pairs, groups = [], {}
    for key in ("F", "O"):
        subset = []
        for scene in stats["scenes"]:
            arms = (key+"0", key+"1")
            a, b = [lookup[scene["arms"][k]["slot"]] for k in arms]
            x, y = a["outcome"], b["outcome"]
            row = {k: scene[k] for k in ("scene", "writer", "changed", "block", "width")}
            row.update(plain=a["slot"], checklist=b["slot"], workflow=key == "O",
                       checklist_first=scene["order"].index(arms[1]) < scene["order"].index(arms[0]),
                       both_delivered=x["delivered"] and y["delivered"], identical=identical(a, b),
                       work_difference=y["work"]-x["work"])
            for metric in TOKENS:
                row[metric] = {k: spent(ledger[row[k]], metric) for k in ("plain", "checklist")}
            subset.append(row)
        groups[key] = contrast(subset)
        pairs.extend(subset)
    if len({p[k] for p in pairs for k in ("plain", "checklist")}) != 128:
        raise ValueError("Unmatched or reused decision")
    return dict(study=plan["study"], groups=groups, pairs=pairs)


def analyze(previous, source):
    return dict(exploratory=True, model_calls=0, difference="checklist minus plain within arm",
                conditional="Both-delivered and identical paths condition on post-assignment actions.",
                original=evaluate(checklist37_public, previous),
                transfer=evaluate(checklist38_public, source))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for field in ("previous", "source", "output"):
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    save(args.output, analyze(args.previous, args.source))
