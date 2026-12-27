"""Offline comparison of feasible breadth and the number of improvements over the old choice."""

from collections import Counter
from itertools import product
import json
from pathlib import Path

from . import rank53_design as design
from .pick52_price_ranks import minima
from .three_pick_geometry import OLD, components, evaluate, require, totals_by_error


SOURCE = Path("research/benchmark-results/release-v53-item-ranks/plan.json")
BEST_AFTER = (6, 6, 11)
FIRST_TEN = set(product((0, 1), repeat=3)) | {BEST_AFTER, (11, 11, 6)}


def menu(family, changed, split, neighbor):
    """Use the public numerical coordinates only. Reprice all items for this exercise."""
    if type(changed) is not bool or type(split) is not bool or neighbor not in (5, 7):
        raise ValueError("Expected two binary settings and a neighbor price of five or seven")
    old = 6 if changed else 4
    x, y = (8, 5) if split else (5, 8)
    amounts = (
        [old, neighbor] + [6]*4 + [4] + [7]*4 + [11],
        [old, neighbor] + [5]*5 + [7]*5,
        [old, neighbor] + [x]*4 + [4] + [y]*4 + [5],
    )
    rows = design.base.roster(family, changed, False)
    return [[(offset, cost) for (offset, _), cost in zip(group, prices, strict=True)]
            for group, prices in zip(rows, amounts, strict=True)]


def copy_vs_uniform(legal):
    """Fixed behavior. One always repeats, the other chooses uniformly among legal triples."""
    old = legal[OLD][1]
    gaps = [old-cost for _, cost in legal.values()]
    return dict(opportunities=len(gaps), old_count_gap=len(gaps)-1,
                more_expensive=sum(v > 0 for v in gaps), same_price=gaps.count(0),
                cheaper=sum(v < 0 for v in gaps), gross_loss=sum(max(0, v) for v in gaps),
                gross_saving=sum(max(0, -v) for v in gaps), net=sum(gaps))


def check_band(legal, width, changed, split, neighbor):
    require(len(legal) == width)
    require(legal[OLD][1] == (18 if changed else 12))
    if width == 1:
        require(set(legal) == {OLD})
        return
    require(FIRST_TEN <= legal.keys())
    bills = [v[1] for v in legal.values()]
    winner = BEST_AFTER if changed else OLD
    require({k for k, (_, price) in legal.items() if price == min(bills)} == {winner})
    require(min(bills) == (14 if changed else 12) and max(bills) == 22)
    require(sum(bills) == 12*(neighbor+(6 if changed else 4))+14+22+19*(width-10))
    require(components(legal)["old_component_size"] == 8)
    extra = Counter(v[1] for k, v in legal.items() if k not in FIRST_TEN)
    costs = (16, 22) if split else (19,)
    require(extra == Counter({cost: (width-10)//len(costs) for cost in costs}))
    better = {k for k, (_, price) in legal.items() if price < legal[OLD][1]}
    original_better = 8 if neighbor == 5 else 1
    added_better = (width-10)//2 if split else 0
    require(len(better) == (original_better+added_better if changed else 0))
    require(all(not any(i == 0 for i in k) for k in legal.keys()-FIRST_TEN))


def compare(family, changed, neighbor):
    flat, split = [menu(family, changed, flag, neighbor) for flag in (False, True)]
    require(flat[:2] == split[:2])
    require(Counter(x[1] for x in flat[2]) == Counter(x[1] for x in split[2]))
    require(minima(flat) == minima(split))
    a, b = evaluate(flat), evaluate(split)
    require(len(a) == len(b) == 1728 and all(a[k][0] == b[k][0] for k in a))
    require(sum(x[1] for x in a.values()) == sum(x[1] for x in b.values()))
    require(all(a[k] == b[k] for k in FIRST_TEN))
    rows = []
    previous = set()
    for w, bound in zip(design.WIDTHS, family["limits"], strict=True):
        ks = {k for k in a if abs(a[k][0]) <= bound}
        require(previous < ks)
        previous = ks
        left, right = [{k: table[k] for k in ks} for table in (a, b)]
        check_band(left, w, changed, False, neighbor)
        check_band(right, w, changed, True, neighbor)
        require(totals_by_error(left) == totals_by_error(right))
        require(minima(flat) & ks == (set() if changed else {OLD}))
        x, y = copy_vs_uniform(left), copy_vs_uniform(right)
        require((x["net"], x["old_count_gap"]) == (y["net"], y["old_count_gap"]))
        rows.append(dict(solutions=w, old=a[OLD][1], best=min(v[1] for v in left.values()),
                         feasible_sum=sum(v[1] for v in left.values()), flat=x, split=y))
    return rows


def enumerate_design(plan):
    design.allowed_slots(plan)
    settings = {}
    families = plan["schedule"]
    for neighbor in (5, 7):
        checks = [dict(stable=compare(g, False, neighbor), repriced=compare(g, True, neighbor))
                  for g in families]
        require(all(t == checks[0] for t in checks))
        settings[f"neighbor_{neighbor}"] = checks[0]
    return dict(model_calls=0, synthetic_only=True, families=len(families),
                triples_per_menu=1728, menu_width_combinations=len(families)*2*2*2*len(design.WIDTHS),
                fixed_policies="copy versus uniform over all feasible triples", **settings)


if __name__ == "__main__":
    print(json.dumps(enumerate_design(json.loads(SOURCE.read_bytes())), sort_keys=True, indent=2))
