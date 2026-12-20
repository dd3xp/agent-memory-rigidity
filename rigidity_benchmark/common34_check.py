"""Zero-model qualification on the actual plans, including incompatible and constant answers."""
from argparse import ArgumentParser
from collections import Counter
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .common34_design import CAP, STUDY, sources, check_plan
from .common34_score import lost, summarize
from .common34_trial import execute
from .diversity_check import check_world, scripted
from .diversity_state import environment, sites
from .rebuild_state import products
from .runner import load, save
from .split_control import edit_mask
from .split_release import PAIRS, build


def graph_check(plan, root):
    check_plan(plan)
    counts, scenes = Counter(), []
    for group in plan["schedule"]:
        name, seed = group["name"], group["menu_seed"]
        mirror, refs = {}, {}
        for item in group["sequence"][::4]:
            idx, w, r = item["target"], item["width"], item["rotation"]
            target, old = PAIRS[idx], PAIRS[item["reference"]]
            here = root/name/str(idx)
            if idx not in refs:
                refs[idx] = build(here/"ref", group["heldout"], seed, "distinct", 4, target)
            task = environment(here/str(w), refs[idx], target, seed, w, r)
            hashes = products(task, old)
            files = {k: v["file"]["sha256"] for family in task.families.values() for k, v in family.items()}
            absolute = [next(h for h, tag in hashes.items() if tag == edit_mask(old, pair)) for pair in PAIRS]
            stamp = digest(canonical([files, absolute]))
            if mirror.setdefault(w, stamp) != stamp or absolute[idx] != task.case["target_sha256"]:
                raise ValueError("Reversing the target must preserve the underlying files and products")
            counts.update(check_world(task, sites(seed, w, r), old, item["goal"], hashes))
            scenes.append(dict(matched_order=idx, reference_order=item["reference"], width=w, scene_sha256=stamp))
    # The two candidate sources occupy all relative ranks equally at each width.
    for width in range(1, 5):
        ranks, matched, directed = Counter(), set(), Counter()
        for g in plan["schedule"]:
            indices = {k: g["contracts"].index(k) for k in g["contracts"]}
            for item in g["sequence"][::4]:
                if item["width"] != width:
                    continue
                target = item["target"]
                opts = sources(target)
                matched.add((target, indices[target]))
                directed[indices[target ^ 2], indices[target ^ 1]] += 1
                for role in ("matched", "east", "west"):
                    ranks[role, indices[opts[role]]] += 1
        if (set(ranks.values()) != {2} or len(ranks) != 12 or len(matched) != 8
                or len(directed) != 8 or any(directed[a, b] != directed[b, a] for a, b in directed)):
            raise ValueError("Unbalanced historical order")
    options = (None, 0, 1, 2, 3)
    constants = 0
    for policy in product(options, repeat=4):
        if any(lost(i, True, x, x) for i, x in enumerate(policy)):
            raise ValueError("False attribution for source-blind policy")
        constants += 1
    for idx in range(4):
        a = sources(idx)
        for key in ("east", "west"):
            if edit_mask(PAIRS[idx], PAIRS[a[key]]) != key:
                raise ValueError("Changed bit orientation")
        if lost(idx, True, a["east"], a["west"]) != 2 or lost(idx, True, a["west"], a["east"]) != -2:
            raise ValueError("Incorrect sign")
    if (len(scenes) != 32 or len(set(s["scene_sha256"] for s in scenes)) != 16
            or constants != 625 or counts["routes"] != 4096):
        raise ValueError("Incomplete pairing, physical controls or placebo")
    if any(lost(i, False, x, y) for i, x, y in product(range(4), options, options)):
        raise ValueError("A loss requires a baseline success")
    return dict(counts), scenes, dict(constants=constants, copy_delta=2, reversal_delta=-2,
                                     baseline_failure_checks=100, rank_checks=4)


def sensitivity():
    """Illustrative positive rejection rates with equal nonzero magnitudes and independent signs."""
    from math import comb
    result = []
    for k in (5, 6, 8, 10, 12, 16, 20, 24, 32):
        possible = [j for j in range(k+1) if 40*sum(comb(k, n) for n in range(j, k+1)) <= 2**k]
        rates = {str(p): sum(comb(k, j)*p**j*(1-p)**(k-j) for j in possible)
                 for p in (.5, .8, .9, .95)}
        result.append(dict(nonzero=k, minimum_positive=min(possible, default=None), rates=rates))
    return result


def qualify(plan):
    with TemporaryDirectory() as td:
        root = Path(td)
        controls, scenes, nulls = graph_check(plan, root/"controls")
        report, calls = execute(root/"suite", plan, scripted, workers=4)
        stats = summarize(plan, report)
        if (len(calls) != CAP or stats["registered"]["net"] != 64 or len(stats["scenes"]) != 32
                or not all(s["fixed_history"]["delivered"] and s["matched"]["delivered"]
                           and all(s[k]["product"] == k for k in ("east", "west")) for s in stats["scenes"])
                or any(c["physical_attempts"][0]["status"] != "fixture" for c in calls)):
            raise ValueError("Synthetic copying and common history control failed")
        return dict(study=STUDY, plan_sha256=check_plan(plan), synthetic_only=True, model_calls=0,
                    physical_controls=controls, sensitivity=sensitivity(), identities=scenes, null_checks=nulls,
                    calibration=stats["registered"], synthetic_outcomes_sha256=digest(canonical(report["rows"])),
                    synthetic_inputs_sha256=digest(canonical([c["payload_sha256"] for c in calls])))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, qualify(load(args.plan)))
