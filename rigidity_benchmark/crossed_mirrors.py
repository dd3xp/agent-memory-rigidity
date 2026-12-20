"""Exploratory stable gains and changed losses on the same files, notes and method counts."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path

from .crossed_design import VIEWS
from .crossed_public import restore
from .runner import load, save


def compute_cell(a, b, expected):
    """If assigned this history twice, did both products equal the history's old product?"""
    return a == b == expected


def exposure(target, other, stable, changed):
    """Both triples are in O, M, S order. The owner's note occurs in M and then S."""
    if target == other or len(stable) != 3 or len(changed) != 3:
        raise ValueError("Two distinct targets and three views required")
    baseline_failed = stable[0] != target
    baseline_delivered = changed[0] == other
    opportunity = baseline_failed and baseline_delivered
    same = compute_cell(stable[1], changed[2], target)
    matches = sum(compute_cell(x, y, target) for x, y in product(stable[1:3], changed[1:3]))
    return dict(opportunity=opportunity, stable_gain=baseline_failed and stable[1] == target,
                changed_loss_to_old=baseline_delivered and changed[2] == target,
                both=opportunity and same, same_product_twice=same,
                swap_matches_of_four=matches if opportunity else 0)


def aligned(exposures):
    """Average the count across swaps, conditioning on baseline and observed products."""
    tally = Counter()
    for item in exposures:
        tally.update({k: int(v) for k, v in item.items()})
    if tally["opportunity"] > len(exposures)//2:
        raise ValueError("At most one source can qualify per pair of no-history outcomes")
    return dict(exposures=len(exposures), counts=dict(tally),
                mean_after_position_swaps=tally["swap_matches_of_four"]/4)


def same_path(data, left, right):
    """Only the two order arguments of the final calculation may vary."""
    def prefix(r):
        if r["submitted"] is None:
            return None
        cmds = data[r["slot"]]
        if len(cmds) < 4 or cmds[-1] != "publish" or cmds[-2].split()[0] != r["final_method"]:
            raise ValueError("Unexpected product path")
        return cmds[:-2], r["final_method"], r["work"]
    first = prefix(left)
    return first is not None and first == prefix(right)


def witnesses(data, scenes):
    """List every direct discordance including reverse examples, in frozen roster order."""
    rows = []
    for scene in scenes:
        for a, b in (("matched", "stale"), ("none", "stale"), ("none", "matched")):
            left, right = scene[a], scene[b]
            if left["product"] == right["product"]:
                continue
            rows.append(dict(block=scene["block"], width=scene["width"], target=scene["target"],
                             views=[a, b], slots=[left["slot"], right["slot"]],
                             products=[left["product"], right["product"]],
                             same_path=same_path(data, left, right)))
    return rows


def orient(scene):
    return tuple(scene[a]["absolute"] for a in VIEWS)


def mirror_data(plan, scenes):
    cells = {(s["block"], s["width"], s["target"]): s for s in scenes}
    if len(cells) != len(scenes):
        raise ValueError("Repeated scene")
    rows = []
    for (block, width, idx), stable in sorted(cells.items()):
        changed = cells[block, width, stable["incompatible"]]
        pair = plan["schedule"][block-1]
        owner = pair["sources"][pair["edge"].index(idx)]
        if changed["incompatible"] != idx or idx == stable["incompatible"]:
            raise ValueError("Not a reciprocal target change")
        score = exposure(idx, changed["target"], orient(stable), orient(changed))
        rows.append(dict(block=block, width=width, source=owner, old_product=idx,
                         stable=[stable[a]["slot"] for a in ("none", "matched")],
                         changed=[changed[a]["slot"] for a in ("none", "stale")], evidence=score))
    return rows


def costs_and_deltas(scenes):
    """Signed delivery effects against a single shared reference per scene."""
    marks = Counter()
    for s in scenes:
        o, m, i = (s[a] for a in VIEWS)
        marks["stable_gain"] += int(m["delivered"]) - int(o["delivered"])
        marks["changed_gain"] += int(i["delivered"]) - int(o["delivered"])
        marks["old_delta"] += int(i["obsolete"]) - int(m["obsolete"])
        for name in VIEWS:
            marks[name+"_work"] += s[name]["work"] + 768
    return dict(n=len(scenes), **marks)


def profiles(scenes):
    strata = defaultdict(list)
    for s in scenes:
        strata[s["width"]].append(s)
    if not strata:
        return {}
    if set(strata) != set(range(1, 5)):
        raise ValueError("Missing method count")
    results = {}
    for k, subset in sorted(strata.items()):
        blocks = sorted({s["block"] for s in subset})
        if any(sum(s["block"] == j for s in subset) != 2 for j in blocks):
            raise ValueError("Missing or excessive target")
        results[str(k)] = dict(all=costs_and_deltas(subset),
                               by_block={str(j): costs_and_deltas([s for s in subset if s["block"] == j])
                                         for j in blocks},
                               omit={str(j): costs_and_deltas([s for s in subset if s["block"] != j])
                                     for j in blocks if len(blocks) > 1})
    return results


def derive(source):
    plan = load(source/"plan.json")
    public = load(source/"actions.json")
    _, stats, _ = restore(plan, public, load(source/"model-decisions.json"))
    scenes = stats["scenes"]
    exposures = mirror_data(plan, scenes)
    paths = {r["slot"]: r["commands"] for r in public["decisions"]}
    return dict(mirrors=exposures, diagnostic=aligned([s["evidence"] for s in exposures]),
                by_width=profiles(scenes), discordances=witnesses(paths, scenes),
                distinct_no_history=len({s["none"]["slot"] for s in scenes}))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, derive(args.source))
