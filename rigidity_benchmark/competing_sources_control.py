"""Offline follow-up to v27. Distinguish an assigned error from an equally stale rival.

No new model data or treatment assignments. Synthetic layouts remain disjoint
from any future registration. Never fill the missing decision in the real data.
"""
from argparse import ArgumentParser
from collections import Counter
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .crossed_history_control import layout_seed
from .crossed_public import restore
from .diversity_check import check_world
from .diversity_state import environment, sites
from .rebuild_state import products
from .runner import load, save
from .split_control import edit_mask
from .split_release import PAIRS, STREAMS, build

CYCLE = ((0, 1), (1, 3), (3, 2), (2, 0))
OPTIONS = (None, 0, 1, 2, 3)
FIXTURE = 94340800


def assignments(target):
    """Use two equally mismatched procedures and score both submitted products."""
    if type(target) is not int or target not in range(4):
        raise ValueError("Expected a present contract")
    result = {"none": None, "matched": target}
    for i, source in enumerate(PAIRS):
        changed = [s for s, a, b in zip(STREAMS, PAIRS[target], source, strict=True) if a != b]
        if changed:
            result[changed[0] if len(changed) == 1 else "both"] = i
    if set(result) != {"none", "matched", "east", "west", "both"} or set(result.values()) != set(OPTIONS):
        raise ValueError("Incomplete set of rival procedures")
    return result


def contrast(target, east, west):
    """Signed count difference per scene. Divide by twice the scene count for a rate."""
    if any(x is not None and (type(x) is not int or x not in range(4)) for x in (east, west)):
        raise ValueError("Unrecognized product")
    lookup = assignments(target)
    def vote(x):
        return int(x == lookup["east"]) - int(x == lookup["west"])
    return vote(east) - vote(west)


def swap_test(values):
    """Swap the two assigned positions independently within each scene under the sharp null."""
    masses = Counter({0: 1})
    total = 0
    for n, x in enumerate(values, 1):
        if type(x) is not int or x not in range(-2, 3):
            raise ValueError("Expected a scene contrast")
        new = Counter()
        for current, weight in masses.items():
            new[current+x] += weight
            new[current-x] += weight
        masses = new
        total += x
    count = sum(masses.values())
    if count == 1:
        return dict(net=0, rate=None, two_sided_p=None)
    if count != 2**n:
        raise ValueError("Lost assignments")
    extreme = sum(w for t, w in masses.items() if abs(t) >= abs(total))
    return dict(net=total, rate=total/(2*n), two_sided_p=extreme/count)


def missing_bounds(scenes):
    """Support bound conditional on the original S outcome in each v27 scene."""
    terms, records = Counter(), {}
    for s in scenes:
        target, offered = s["target"], s["incompatible"]
        ids = assignments(target)
        if offered not in (ids["east"], ids["west"]):
            raise ValueError("Need exactly one mismatch in the recorded assignment")
        slot, observed = s["stale"]["slot"], s["stale"]["absolute"]
        if slot in records:
            raise ValueError("Repeated exposure")
        if (observed == offered) != s["stale"]["obsolete"]:
            raise ValueError("Inconsistent submitted product")
        def score(other):
            if offered == ids["east"]:
                return contrast(target, observed, other)
            return contrast(target, other, observed)
        legal = {score(other) for other in OPTIONS}
        if score(observed) != 0:
            raise ValueError("A source-blind response must cancel")
        a = score(None)
        if legal != {a-1, a, a+1}:
            raise ValueError("Non-sharp range")
        terms[a] += 1
        records[slot] = [min(legal), max(legal)]
    n = len(records)
    summed = [sum(t[k] for t in records.values()) for k in (0, 1)]
    return dict(scenes=n, recorded=dict(assigned=terms[1], rival=terms[-1], other=terms[0]),
                missing=n, net_bounds=summed, rate_bounds=[x/(2*n) for x in summed] if n else None,
                no_effect_feasible_everywhere=True)


def rotation(panel, width):
    """The one-method menu has only a single labeling."""
    if panel not in range(4) or width not in range(1, 5):
        raise ValueError("Unknown panel or width")
    return panel % 3 if width > 1 else 0


def design():
    """Each of four targets occurs twice at every width, once on each side of the schedule."""
    targets, roles, writers = Counter(), Counter(), Counter()
    for h, pair in enumerate(CYCLE):
        for pos, goal in enumerate(pair):
            targets[goal, pos] += 1
            for w in range(1, 5):
                for arm, key in assignments(goal).items():
                    roles[goal, w, arm] += 1
                    if key is not None:
                        writers[h, key] += 1
    if (len(targets) != 8 or set(targets.values()) != {1} or len(roles) != 80 or set(roles.values()) != {2}
            or len(writers) != 16 or set(writers.values()) != {8}):
        raise ValueError("Panel imbalance")
    return dict(panels=4, targets=CYCLE, scenes=32, scenes_per_target_width=2,
                sources=16, matched_sources=8, exposures_per_source=8,
                potential_learning_calls=48, potential_transfer_calls=sum(roles.values()))


def controls():
    """Enumerate deterministic target-only policies. Each ignores which competing note was shown."""
    tests = 0
    for policy in product(OPTIONS, repeat=4):
        for target, output in enumerate(policy):
            if contrast(target, output, output) != 0:
                raise ValueError("False attribution to note identity")
        tests += 1
    grids = []
    for i in range(4):
        a = assignments(i)
        values = Counter(contrast(i, x, y) for x, y in product(OPTIONS, repeat=2))
        if (values != {-2: 1, -1: 6, 0: 11, 1: 6, 2: 1}
                or contrast(i, a["east"], a["west"]) != 2 or contrast(i, a["west"], a["east"]) != -2):
            raise ValueError("Score fails contact or reversal checks")
        grids.append(dict(target=i, roles=a, counts={str(k): v for k, v in values.items()}))
    return dict(equal_output_policies=tests, cells=grids)


def physical():
    counts, stamps = Counter(), []
    with TemporaryDirectory() as tmp:
        for h, pair in enumerate(CYCLE):
            seed = layout_seed(FIXTURE+5000*(h+1), set(), h)
            seen = {}
            for target in pair:
                base = Path(tmp)/str(h)/str(target)
                config = assignments(target)
                ref = build(base/"base", FIXTURE+h, seed, "distinct", 4, PAIRS[target])
                for w in range(1, 5):
                    r = rotation(h, w)
                    task = environment(base/str(w), ref, PAIRS[target], seed, w, r)
                    records = {k: v["file"]["sha256"] for family in task.families.values() for k, v in family.items()}
                    for side in STREAMS:
                        old = PAIRS[config[side]]
                        hashes = products(task, old)
                        absolute = [next(key for key, value in hashes.items() if value == edit_mask(old, rule))
                                    for rule in PAIRS]
                        stamp = digest(canonical([records, absolute]))
                        if (absolute[target] != task.case["target_sha256"] or len(set(absolute)) != 4
                                or seen.setdefault(w, stamp) != stamp):
                            raise ValueError("Product identity changed under reassignment")
                        counts.update(check_world(task, sites(seed, w, r), old, side, hashes))
            stamps.append(digest(canonical(sorted(seen.values()))))
    if len(set(stamps)) != 4 or counts["routes"] != 8192:
        raise ValueError("Missing coverage")
    return dict(panels=stamps, distinct_scenes=32, checks_per_scene=2, **counts)


def run(path):
    _, stats, _ = restore(load(path/"plan.json"), load(path/"actions.json"), load(path/"model-decisions.json"))
    return dict(model_calls=0, post_hoc=True, synthetic_layouts_only=True, registered=False,
                v27_support=missing_bounds(stats["scenes"]), balance=design(), null_controls=controls(),
                physical=physical())


if __name__ == "__main__":
    args = ArgumentParser(description=__doc__)
    args.add_argument("source", type=Path)
    args.add_argument("output", type=Path)
    parsed = args.parse_args()
    save(parsed.output, run(parsed.source))
