"""Within-history amount information experiment. No response data or network access."""
from collections import Counter
from functools import lru_cache
from itertools import combinations, product
import json
from random import Random
from secrets import randbelow

from research.build_reuse import canonical
from . import distant_jobs as jobs
from .distant49_design import BODY_BOUND, SOURCE, WIDTHS, job


PARENT = "4045d34a34f39229aef164bd22401e564ddbf9a6"
STUDY = "release-v51-amount-aid"
WRITERS = 3
TASKS = tuple(product(WIDTHS, (False, True)))
CELLS = tuple(product(WIDTHS, (False, True), (False, True)))
CAP, ATTEMPT_CAP = WRITERS * (3 + 2 * len(CELLS)), 120


def amount_triples(amounts, target):
    """Only these two inputs can affect the hint. Check the three-row reduction."""
    if (len(amounts) != len(jobs.NAMES) or type(target) is not int
            or any(type(x) is not int or x <= 0 for x in amounts)
            or not 2*max(amounts) < target < 4*min(amounts)):
        raise ValueError("Three contributions are not guaranteed")
    groups = Counter(t for t in combinations(sorted(amounts), 3) if sum(t) == target)
    if len(groups) != 2 or sorted(groups.values()) != [20, 125]:
        raise ValueError("Unexpected amount classes")
    return groups


def hint(spec, reverse):
    if type(reverse) is not bool:
        raise ValueError("Bad display order")
    counts = amount_triples([r["amount"] for r in spec["streams"]], spec["target"])
    return dict(exact_amount_requires="Exactly three nonzero contributions. Their amounts "
                "must be one of the following two multisets, in any order.",
                possibilities=[list(x) for x in sorted(counts, reverse=reverse)])


def lottery():
    return [randbelow(2) for _ in range(WRITERS * len(CELLS))]


def assign(plan, allocation):
    if (type(allocation) is not list or len(allocation) != WRITERS * len(CELLS)
            or any(type(x) is not int or x not in (0, 1) for x in allocation)):
        raise ValueError("Invalid allocation")
    return {x["slot"]: ("facts", "procedure")[allocation[x["scene"]-1] ^ x["position"]]
            for g in plan["schedule"] for x in g["sequence"]}


@lru_cache(maxsize=3)
def _schedule(seed):
    slots = iter(f"formal-{i:04}" for i in range(1, CAP+1))
    layouts = Random("layout-51-"+seed).sample(jobs.LAYOUTS, WRITERS)
    reverse = [False, True, bool(Random("odd-51-"+seed).getrandbits(1))]
    Random("display-51-"+seed).shuffle(reverse)
    roster = [dict(jobs.family(f"amount51-{seed}-{i}"), owner=i+1, layout=layouts[i],
                   reverse=reverse[i], acquisition=[next(slots) for _ in range(3)], sequence=[])
              for i in range(WRITERS)]
    # Each comparison of the two aid levels consists of two adjacent memory pairs.
    scene = 0
    for g in roster:
        rng = Random(f"order-51-{seed}-{g['owner']}")
        aided_first = {c: set(rng.sample(WIDTHS, 2)) for c in (False, True)}
        for width, changed in rng.sample(TASKS, len(TASKS)):
            first = width in aided_first[changed]
            for aid in (first, not first):
                scene += 1
                for pos in (0, 1):
                    g["sequence"].append(dict(slot=next(slots), scene=scene, width=width,
                                              changed=changed, aid=aid, position=pos))
    return canonical(roster)


def build(seed):
    if type(seed) is not str or len(seed) != 64 or set(seed)-set("0123456789abcdef"):
        raise ValueError("Invalid seed")
    return dict(study=STUDY, parent=PARENT, model=SOURCE, seed=seed, attempt_cap=ATTEMPT_CAP,
                max_body_bytes=BODY_BOUND, schedule=json.loads(_schedule(seed)))


def allowed_slots(plan):
    if canonical(plan) != canonical(build(plan["seed"])):
        raise ValueError("Changed roster")
    slots = {}
    for g in plan["schedule"]:
        common = dict(model=SOURCE, block=g["owner"])
        for slot, stage in zip(g["acquisition"], ("old1", "old2", "write"), strict=True):
            slots[slot] = dict(**common, phase="acquisition", stage=stage)
        for x in g["sequence"]:
            slots[x["slot"]] = dict(**common, phase="evaluation", **{k: v for k, v in x.items() if k != "slot"})
    if set(slots) != {f"formal-{i:04}" for i in range(1, CAP+1)}:
        raise ValueError("Incomplete coverage")
    return slots


def qualification(plan):
    allowed_slots(plan)
    seen, layouts, display = set(), set(), set()
    for g in plan["schedule"]:
        jobs.qualify(g)
        layouts.add(tuple(g["layout"]))
        display.add(g["reverse"])
        seen.update(canonical(j) for j in g["old"])
        hints = set()
        if Counter((x["width"], x["changed"], x["aid"]) for x in g["sequence"]) != Counter(
                {c: 2 for c in CELLS}):
            raise ValueError("Unbalanced cells")
        previous = {}
        for w in WIDTHS:
            stable, changed = [job(g, dict(width=w, changed=c)) for c in (False, True)]
            left, right = jobs.options(stable), jobs.options(changed)
            if (left.keys() != right.keys() or not previous.items() < left.items()
                    or len(left) != w or any(left[k]+right[k] != 136 for k in left)):
                raise ValueError("Unmatched tariff or non-nested plans")
            previous = left
            for spec in (stable, changed):
                seen.add(canonical(spec))
                hints.add(canonical(hint(spec, g["reverse"])))
                if len(jobs.options(spec, False)) != 145:
                    raise ValueError("Unexpected amount-only possibilities")
        if len(hints) != 1:
            raise ValueError("Hint depends on width or prices")
    if len(seen) != WRITERS*10 or len(layouts) != WRITERS or len(display) != 2:
        raise ValueError("Duplicate job, layout or one-sided presentation")
    return dict(model_calls=0, jobs=len(seen), practice=2*WRITERS, histories=WRITERS,
                unique_targets=len(TASKS)*WRITERS, layouts=len(layouts), streams=17,
                amount_only_row_sets=145, hint_options=2, widths=list(WIDTHS),
                all_order_plans=2**17, arbitrary_triples=680, work_gap=12)
