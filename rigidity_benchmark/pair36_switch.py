"""Can one verified workflow both rescue delivery and induce its own error?

A writer can show that transition only when the no-note results differ across
two adjacent targets. Count opportunities separately from observed transitions.
No hypothesis test pools the releases or uses these post-hoc selections.
"""
from argparse import ArgumentParser
from collections import defaultdict
from itertools import product
from pathlib import Path

from research.build_reuse import canonical, digest
from . import common34_public, bank35_public, pair36_public
from .bank_exposure import MODES
from .common34_design import VIEWS
from .common34_layers import signature
from .runner import load, save

F, M, E, W = VIEWS
BATCHES = ("release-v34-common-records", "release-v35-record-bank", "release-v36-paired-examples")
READERS = (common34_public.restore, bank35_public.restore, pair36_public.restore)
FILES = ("plan.json", "actions.json", "model-decisions.json")


def classify(first, second, left, right, alternative):
    """Y = the matched writer's old product on the changed target, not any miss."""
    if not all(type(v) is bool for v in (first, second, left)):
        raise ValueError("Delivery must be observed")
    if right not in ("target", "old", "other", "none") or alternative not in ("target", "old", "other", "none"):
        raise ValueError("Invalid product")
    opportunity = not first and second
    benefit = not first and left
    loss = second and right != "target"
    joint = benefit and loss
    hit = joint and right == "old"
    rival = benefit and second and alternative == "old"
    return dict(opportunity=opportunity, benefit=benefit, loss=loss, aligned=loss and right == "old",
                joint=joint, joint_old=hit, rival_old=rival, both_old=hit and rival,
                exclusive_old=hit and not rival, rival_only=rival and not hit)


def link(a, b, records):
    x, y = a["target"], b["target"]
    diff = x ^ y
    if diff not in {1, 2} or any(a[k] != b[k] for k in ("block", "width", "rotation")):
        raise ValueError("Targets do not form a one-side switch with a fixed menu")
    own, rival = (E, W) if diff == 2 else (W, E)
    stable, changed, alt = a[M], b[own], b[rival]
    if (stable["owner"] != changed["owner"] or stable["owner"] == alt["owner"]
            or stable["source"] != x or changed["source"] != x or alt["source"] != (y ^ (3-diff))):
        raise ValueError("Missing original author or competing order")

    def status(r):
        product_id = r["absolute"]
        if r["delivered"] != (product_id == y):
            raise ValueError("Delivery inconsistent with product")
        return {y: "target", x: "old", None: "none"}.get(product_id, "other")

    flags = classify(a[F]["delivered"], b[F]["delivered"], stable["delivered"], status(changed), status(alt))
    base = signature(records[b[F]["slot"]])
    same = base is not None and base == signature(records[changed["slot"]])
    return dict(block=a["block"], width=a["width"], writer=stable["owner"], prior=x, switched=y,
                stable_control=a[F]["slot"], stable_note=stable["slot"], changed_control=b[F]["slot"],
                changed_note=changed["slot"], changed_rival=alt["slot"], stable_control_ok=a[F]["delivered"],
                changed_control_ok=b[F]["delivered"], compatible_ok=stable["delivered"],
                stale_result=status(changed), rival_result=status(alt), **flags,
                joint_old_same_path=flags["joint_old"] and same,
                discriminating=flags["exclusive_old"] and alt["delivered"] and same)


def aggregate(scenes, records):
    cells = defaultdict(list)
    for scene in scenes:
        cells[scene["block"], scene["width"]].append(scene)
    links = []
    for a, b in cells.values():
        links.extend([link(a, b, records), link(b, a, records)])
    if len(links) != len({(r["width"], r["writer"]) for r in links}):
        raise ValueError("Duplicated author and width")
    fields = tuple(classify(False, True, True, "old", "target")) + ("joint_old_same_path", "discriminating")
    count = {k: sum(r[k] for r in links) for k in fields}
    if (not count["discriminating"] <= count["exclusive_old"] <= count["joint_old"] <= count["joint"]
            <= count["opportunity"] <= len(cells)
            or count["opportunity"] != sum(a[F]["delivered"] != b[F]["delivered"] for a, b in cells.values())
            or count["joint_old"] - count["rival_old"] != count["exclusive_old"] - count["rival_only"]):
        raise ValueError("Incorrect mirror denominator")
    return dict(paired_targets=len(cells), writer_positions=len(links), writers=len({r["writer"] for r in links}),
                counts=count, links=links)


def bound():
    """Two reciprocal author roles share the same two reference decisions."""
    maxima = {}
    outcomes = ("target", "old", "other", "none")
    for f0, f1 in product((False, True), repeat=2):
        totals = []
        for m0, m1 in product((False, True), repeat=2):
            for q, r, s, t in product(outcomes, repeat=4):
                left = classify(f0, f1, m0, q, r)
                right = classify(f1, f0, m1, s, t)
                totals.append(int(left["joint_old"])+int(right["joint_old"]))
        key = f"{int(f0)}{int(f1)}"
        maxima[key] = max(totals)
        if maxima[key] != int(f0 != f1):
            raise ValueError("Unattainable or violated bound")
    return dict(configurations=4096, maximum_per_target_pair=maxima)


def replay(index, folder):
    if index not in range(3) or type(index) is not int:
        raise ValueError("Unknown release")
    args = [load(folder/k) for k in FILES]
    rows, scores, *_ = READERS[index](*args)
    records = {r["slot"]: r for r in rows}
    groups = {}
    variants = (("common",), MODES, ("split",))[index]
    for mode in variants:
        scenes = []
        for s in scores["scenes"]:
            cells = s.get("arms", s)
            arms = {k: cells[k][mode] if index == 1 else cells[k] for k in VIEWS}
            meta = {k: s[k] for k in ("block", "width", "rotation", "target")}
            scenes.append(dict(**meta, **arms))
        groups[mode] = aggregate(scenes, records)
    return dict(same_examples_across_targets=index != 2, decisions=len(records),
                sha256={k: digest((folder/k).read_bytes()) for k in FILES},
                rows_sha256=digest(canonical(rows)), conditions=groups)


def analyze(folders):
    if len(folders) != len(BATCHES):
        raise ValueError("Expected three independently verified batches")
    data = {k: replay(i, p) for i, (k, p) in enumerate(zip(BATCHES, folders, strict=True))}
    if tuple(d["decisions"] for d in data.values()) != (128, 192, 128):
        raise ValueError("Missing held-out paths")
    return dict(exploratory=True, new_calls=0, bound=bound(), results=data)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    options = parser.parse_args()
    save(options.output, analyze([options.input/k for k in BATCHES]))
