"""Descriptive label reassignment benchmark. No null distribution or new actions."""
from argparse import ArgumentParser
from collections import Counter
from itertools import permutations
from math import factorial, prod
from pathlib import Path

from .diversity_design import check_plan, target_for
from .diversity_profiles import VIEWS, derive
from .runner import load, save
from .split_release import PAIRS


def _index(old, relative):
    return PAIRS.index(target_for(old, relative))


def _describe(values, actual):
    return dict(observed=actual, average=sum(values)/len(values), lowest=min(values),
                highest=max(values), histogram=dict(sorted(Counter(map(str, values)).items())))


def reassign(plan, scores):
    """Keep physical targets and decisions. Change only the analyst's historical label."""
    check_plan(plan)
    derive(scores)
    roster = {r["lesson"]["owner"]: tuple(r["lesson"]["orders"]) for r in plan["acquisition"]}
    pairs = scores["changed"]+scores["stable"]
    owners = sorted({r["owner"] for r in pairs})
    labels = tuple(PAIRS.index(roster[h]) for h in owners)
    if not owners:
        return {"eligible": 0, "assignments": 0, "summary": None}
    counts = {v: {h: [0]*len(PAIRS) for h in owners} for v in VIEWS}
    for row in pairs:
        h = row["owner"]
        old = roster[h]
        target = _index(old, row["goal"])
        for v in VIEWS:
            published = row[v]["submitted"]
            if published is not None and _index(old, published) != target:
                counts[v][h][_index(old, published)] += 1

    def matches(assignment):
        f, w = (sum(counts[v][h][idx] for h, idx in zip(owners, assignment, strict=True))
                for v in VIEWS)
        return f, w, w-f

    actual = matches(labels)
    expected = tuple(sum(r[v]["obsolete"] for r in scores["changed"]) for v in VIEWS)
    if actual[:2] != expected:
        raise ValueError("Observed wrong products or old orders disagree")
    variants = [matches(a) for a in sorted(set(permutations(labels)))]
    if len(variants) != factorial(len(labels))//prod(factorial(n) for n in Counter(labels).values()):
        raise ValueError("Duplicate historical assignment")
    stats = {v: _describe([r[i] for r in variants], actual[i])
             for i, v in enumerate((*VIEWS, "note_minus_facts"))}
    return dict(eligible=len(owners), owners=owners, changed_pairs_per_assignment=12*len(owners),
                reference_orders=list(PAIRS), true_indices=labels, assignments=len(variants),
                wrong_products_by_absolute_recipe=counts, summary=stats)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = reassign(load(args.source/"plan.json"), load(args.source/"analysis/scores.json"))
    save(args.output, result)
