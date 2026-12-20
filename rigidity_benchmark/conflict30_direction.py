"""Exploratory attribution of submitted error directions across the crossed 2x2.

A score is an observed change, including partial changes. It is never a
classification of an agent's intent. All comparisons include missing actions.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path

from .conflict30_public import details, restore
from .runner import load, save

SIDES = (1, -1)
LABELS = {2: "tracks", -2: "reverses", 1: "one_tracks", -1: "one_reverses", 0: "no_shift"}


def encode(row, rebuilt_only):
    """Read absolute East (+1) and West (-1) error identities from order arguments."""
    order = row["submitted"]
    if order is None or (rebuilt_only and row["route"] == "direct"):
        return 0
    return {2: 1, 1: -1}.get(row["target"] ^ order, 0)


def components(matrix):
    if set(matrix) != set(product(SIDES, (*SIDES, 0))) or any(v not in (-1, 0, 1) for v in matrix.values()):
        raise ValueError("Incomplete or invalid six-way attribution")
    a, b, c, d = (matrix[k] for k in product(SIDES, repeat=2))
    note = (a-b, c-d)
    receipt = (a-c, b-d)
    if sum(note)+sum(receipt) != 2*(a-d) or sum(receipt)-sum(note) != 2*(b-c):
        raise ValueError("Broken crossed contrasts")
    return dict(note=note, receipt=receipt, off=(matrix[1, 0]-matrix[-1, 0],))


def aggregate(rows):
    output = {}
    for name in ("note", "receipt", "off"):
        values = [v for r in rows for v in r[name]]
        counts = Counter(values)
        n = len(values)
        net = sum(values)
        output[name] = dict(comparisons=n, numerator=net, denominator=2*n,
                            mean=net/(2*n) if n else None,
                            **{tag: counts[v] for v, tag in LABELS.items()})
        if name != "off":
            output[name]["consistent_both"] = sum(r[name] == (2, 2) for r in rows)
            output[name]["reversed_both"] = sum(r[name] == (-2, -2) for r in rows)
    return output


def crossed(items, rebuilt_only):
    grouped, attributes = defaultdict(dict), {}
    for row in items:
        scene = row["scene"]
        current = {2: 1, 1: -1}[row["target"] ^ row["incumbent"]]
        index = current, {"off": 0, "aligned": current, "contrary": -current}[row["arm"]]
        attrs = row["panel"], row["target"], row["width"]
        if index in grouped[scene] or attrs != attributes.setdefault(scene, attrs):
            raise ValueError("Unpaired action or duplicated cell")
        grouped[scene][index] = encode(row, rebuilt_only)
    scenes = []
    for scene, values in sorted(grouped.items()):
        panel, target, width = attributes[scene]
        scenes.append(dict(scene=scene, panel=panel, target=target, width=width, **components(values)))
    summary = aggregate(scenes)
    for key in ("panel", "width"):
        summary[key] = {str(x): aggregate([r for r in scenes if r[key] == x])
                        for x in sorted({r[key] for r in scenes})}
    summary["scenes"] = scenes
    return summary


def analyze(source, output):
    plan = load(source/"plan.json")
    public = load(source/"actions.json")
    ledger = load(source/"model-decisions.json")
    rows, stats, _ = restore(plan, public, ledger)
    items = list(details(plan, rows, ledger, public["pipe_required"]))
    result = dict(submitted=crossed(items, False), rebuilt=crossed(items, True))
    for k, table in result.items():
        if len(table["scenes"]) != 8*stats["eligible"]:
            raise ValueError("Missing transfer scene")
        # A change of 2 requires a switch between the two specific wrong orders.
        # A change of 1 involves a zero code, e.g. a correct or absent product.
        receipt = sum(((1 if r["route"] == "repeat" or
                       (k == "submitted" and r["route"] == "direct") else -int(r["route"] == "opposite")))
                      for r in items if r["arm"] == "off")
        if receipt != table["off"]["numerator"]:
            raise ValueError("Absolute errors disagree with the relative controls")
    save(output/"direction.json", result)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    analyze(args.source, args.output)
