"""A fixed old-plan override on each public numerical instance, with no model data."""
from fractions import Fraction
from itertools import product
import json
from pathlib import Path

from . import distant_jobs as jobs
from .distant49_design import allowed_slots


def expectations(prices, old, share):
    """Enumerate a known lottery. The independent control is uniform over valid plans."""
    if type(share) is not Fraction or not 0 <= share <= 1 or old not in prices:
        raise ValueError("Invalid override lottery or reference plan")
    uniform = Fraction(1, len(prices))
    floor = min(prices.values())
    old_rate = cheapest = charged = Fraction()
    for plan, price in prices.items():
        mass = share * (plan == old) + (1-share) * uniform
        old_rate += mass * (plan == old)
        charged += mass * price
        cheapest += mass * (price == floor)
    return old_rate, cheapest, charged


def compare(stable, changed, share):
    if stable.keys() != changed.keys():
        raise ValueError("Feasible sets differ")
    floor = min(stable.values())
    old, = [p for p in stable if stable[p] == floor]
    if ((stable[old], changed[old], min(changed.values())) != (62, 74, 62)
            or any(stable[p]+changed[p] != 136 for p in stable)):
        raise ValueError("Price reversal differs")
    result = {}
    for label, prices in (("stable", stable), ("changed", changed)):
        base, hit, cost = expectations(prices, old, Fraction(0))
        rate, optimal, paid = expectations(prices, old, share)
        if cost != 68 or rate-base != share*(1-base) or paid-cost != share*(prices[old]-cost):
            raise ValueError("Unexpected price distribution or weighting")
        old_term = 12*(rate-base) if label == "changed" else Fraction(0)
        result[label] = dict(uniform_old=str(base), mixed_old=str(rate), old_gap=str(rate-base),
                             uniform_optimal=str(hit), mixed_optimal=str(optimal),
                             uniform_cost=str(cost), mixed_cost=str(paid), price_gap=str(paid-cost),
                             old_component=str(old_term), residual=str(paid-cost-old_term))
    return dict(width=len(stable), **result)


def evaluate(plan, share=Fraction(1, 4)):
    allowed_slots(plan)
    first = None
    n = 0
    for group, layout in product(plan["schedule"], jobs.LAYOUTS):
        rows = []
        for w in jobs.WIDTHS:
            a, b = (jobs.options(jobs.heldout(group, layout, w, f, False)) for f in (False, True))
            item = compare(a, b, share)
            if item["width"] != w:
                raise ValueError("Wrong number of accepted plans")
            rows.append(item)
        if first is not None and rows != first:
            raise ValueError("Layout changed null curve")
        first = rows
        n += 1
    return dict(lottery="uniform accepted plans with a fixed override", override=str(share),
                model_calls=0, empirical=False, public_roster_layouts=n, rows=first)


if __name__ == "__main__":
    path = Path(__file__).resolve().parents[1]/"research/benchmark-results/release-v49-distant/plan.json"
    print(json.dumps(evaluate(json.loads(path.read_bytes())), indent=2, sort_keys=True))
