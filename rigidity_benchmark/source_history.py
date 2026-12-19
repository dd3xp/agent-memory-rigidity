"""Explore a pre-existing difference between old histories using only observed orders."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from research.build_reuse import canonical, digest
from .runner import load, save
from .semantic_design import CONTRACT, RECIPE
from .source_design import LINK_KEYS, LINKS_SHA, PHYSICAL, STUDY, histories
from .source_score import transition


def classify(parent):
    bank = parent["histories"]
    links = [{k: h[k] for k in LINK_KEYS} for h in bank]
    if digest(canonical(links)) != LINKS_SHA:
        raise ValueError("Wrong source cohort")
    orders = {RECIPE[CONTRACT[w]]: c for c, w in PHYSICAL.items()}
    output = {}
    for old, h in zip(bank, histories(), strict=True):
        if any(old[k] != h[k] for k in ("block", "learned", "cohort")):
            raise ValueError("Old history labels changed")
        tasks = old["old_tasks"]
        if len(tasks) != 2 or not all(t["exact"] for t in tasks):
            raise ValueError("Expected two delivered source tasks")
        path = ["".join(orders[e["action"][1]] for e in t["trace"] if e["status"] == "materialized")
                for t in tasks]
        if not all(seq.endswith(h["learned"]) for seq in path):
            raise ValueError("No old successful operation")
        output[h["block"], h["learned"]] = dict(block=h["block"], learned=h["learned"], orders=path,
                                                both_orders=len(set("".join(path))) == 2,
                                                note_words=old["write"]["words"])
    return output


def describe(rows, a):
    shifts = Counter(transition(r["bare"], r[a]) for r in rows)
    return dict(states=len(rows), blocks=len({r["block"] for r in rows}), changes=dict(shifts),
                totals={arm: {field: sum(r[arm][field] for r in rows)
                              for field in ("wrong", "no_operation", "immediate", "exact", "repaired")}
                        for arm in ("bare", a)})


def analyze(parent, rows):
    bank = classify(parent)
    groups = {}
    for c in PHYSICAL:
        matched = [r for r in rows if r["matched"] and r["current"] == c]
        for learned in PHYSICAL:
            group = {}
            for label, both in (("one_order", False), ("both_orders", True)):
                sample = [r for r in matched if bank[r["block"], learned]["both_orders"] == both]
                group[label] = {k: describe(sample, k+"_"+learned) for k in ("trace", "note")}
            groups[learned+"_on_"+c] = group
    return dict(study=STUDY, scope="exploratory, history quality was not randomized",
                source_tasks=list(bank.values()), matched=groups)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("parent", type=Path)
    parser.add_argument("assignments", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, analyze(load(args.parent), load(args.assignments)))
