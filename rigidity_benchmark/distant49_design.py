"""One held-out 17-row comparison across four nested feasible sets and two prices."""
from collections import Counter
from functools import lru_cache
from itertools import product
import json
from math import comb
from random import Random
from secrets import randbelow

from research.build_reuse import canonical
from . import distant_jobs as jobs
from .distant_request import SOURCE
from .price44_design import BODY_BOUND

PARENT = "23bb886467d57a1c5e174c28988b0e800769b7bb"
STUDY = "release-v49-distant"
WRITERS, WIDTHS = 24, jobs.WIDTHS
CONDITIONS = tuple(product(WIDTHS, (False, True)))
CAP, ATTEMPT_CAP = WRITERS * (3 + 2 * len(CONDITIONS)), 552
WEIGHTS = (-3, -1, 1, 3)


def lottery():
    """Private independent presentation order for each matched comparison."""
    return [randbelow(2) for _ in range(WRITERS * len(CONDITIONS))]


def assign(plan, allocation):
    if (type(allocation) is not list or len(allocation) != WRITERS * len(CONDITIONS)
            or any(type(c) is not int or c not in (0, 1) for c in allocation)):
        raise ValueError("Invalid allocation")
    return {x["slot"]: ("facts", "procedure")[allocation[x["scene"]-1] ^ x["position"]]
            for g in plan["schedule"] for x in g["sequence"]}


def job(g, x):
    return jobs.heldout(g, g["layout"], x["width"], x["changed"], False)


@lru_cache(maxsize=4)
def _schedule(seed):
    slots = iter(f"formal-{i:04}" for i in range(1, CAP+1))
    families = [jobs.family(f"v49-{seed}-{i}") for i in range(WRITERS)]
    layouts = list(jobs.LAYOUTS) * (WRITERS//4)
    Random("balanced-layout-"+seed).shuffle(layouts)
    order = Random("order-"+seed)
    groups, orders = [], []
    for i, family in enumerate(families):
        groups.append(dict(family, owner=i+1, layout=layouts[i], sequence=[],
                           acquisition=[next(slots) for _ in range(3)]))
        orders.append(order.sample(CONDITIONS, len(CONDITIONS)))
    for turn in range(len(CONDITIONS)):
        for g, cells in zip(groups, orders, strict=True):
            width, changed = cells[turn]
            for pos in range(2):
                g["sequence"].append(dict(slot=next(slots), position=pos, width=width,
                                          scene=turn*WRITERS+g["owner"], changed=changed))
    return canonical(groups)


def build(seed):
    if type(seed) is not str or len(seed) != 64 or set(seed)-set("0123456789abcdef"):
        raise ValueError("Invalid numeric seed")
    return dict(study=STUDY, parent=PARENT, model=SOURCE, seed=seed, attempt_cap=ATTEMPT_CAP,
                max_body_bytes=BODY_BOUND, schedule=json.loads(_schedule(seed)))


def allowed_slots(plan):
    if canonical(plan) != canonical(build(plan["seed"])):
        raise ValueError("Different roster or schedule")
    slots = {}
    for g in plan["schedule"]:
        common = dict(model=SOURCE, block=g["owner"])
        for stage, slot in zip(("old1", "old2", "write"), g["acquisition"], strict=True):
            slots[slot] = dict(**common, phase="acquisition", stage=stage)
        for x in g["sequence"]:
            slots[x["slot"]] = dict(**common, phase="evaluation", **{k: v for k, v in x.items() if k != "slot"})
    if set(slots) != {f"formal-{n:04}" for n in range(1, CAP+1)}:
        raise ValueError("Incomplete slot coverage")
    return slots


def directional_power(n, nonzero, upward):
    """Probability of a positive two-sided sign test under independent, equal size shifts."""
    result = 0.
    for m in range(1, n+1):
        informative = comb(n, m)*nonzero**m*(1-nonzero)**(n-m)
        for k in range(m//2+1, m+1):
            if 40*sum(comb(m, j) for j in range(k, m+1)) <= 2**m:
                result += informative*comb(m, k)*upward**k*(1-upward)**(m-k)
    return result


def qualification(plan):
    allowed_slots(plan)
    unique, counts, layouts = set(), Counter(), Counter()
    for g in plan["schedule"]:
        counts.update(jobs.qualify(g))
        layouts[tuple(g["layout"])] += 1
        unique.update(canonical(j) for j in g["old"])
        reference, prior, local = None, {}, {}
        for width in WIDTHS:
            jobs_by_price = [job(g, dict(width=width, changed=flag)) for flag in (False, True)]
            stable, changed = [jobs.options(j) for j in jobs_by_price]
            if (not prior.items() < stable.items() or stable.keys() != changed.keys()
                    or any(stable[p]+changed[p] != 136 for p in stable)
                    or sorted(stable.values()) != sorted(changed.values())):
                raise ValueError("Nesting or matched price failed")
            unique.update(canonical(j) for j in jobs_by_price)
            for flag, (j, prices) in enumerate(zip(jobs_by_price, [stable, changed], strict=True)):
                winner, = jobs.geometry.minima(prices)
                near = {s for s in prices if len(s ^ winner) <= 2}
                if (near != local.setdefault(flag, near) or Counter(prices.values())[64] != 1
                        or len(jobs.geometry.minima(jobs.options(j, False))) != 1+flag):
                    raise ValueError("Neighborhood or price-only shortcut")
            rows = jobs_by_price[0]["streams"]
            if reference:
                if (sum(r["volume"] != p["volume"] for r, p in zip(rows, reference, strict=True)) != 2
                        or sorted(r["volume"] for r in rows) != sorted(r["volume"] for r in reference)
                        or any(any(r[k] != p[k] for k in ("stream", "amount", "prices"))
                               for r, p in zip(rows, reference, strict=True))):
                    raise ValueError("Changes outside a single volume swap")
            reference, prior = rows, stable
    if layouts != Counter({l: WRITERS//4 for l in jobs.LAYOUTS}) or len(unique) != 10*WRITERS:
        raise ValueError("Duplicate task or unbalanced layouts")
    return dict(model_calls=0, jobs=len(unique), practice=counts["practice_jobs"],
                counterfactuals=counts["counterfactuals"], widths=list(WIDTHS),
                histories=WRITERS, matched_jobs=8*WRITERS, layouts=len(layouts),
                histories_per_layout=WRITERS//4, streams=17, work_gap=12,
                hypothetical_detection=[dict(nonzero=x, positive_given_nonzero=0.8,
                    probability=round(directional_power(WRITERS, x, .8), 6)) for x in (.1, .25, .5, .75, 1.)])
