"""Synthetic control for separating a prior administrative choice from a prior route.

Both tickets have a prepayment. A review permits separate assignments, and
bundling needs one shared assignment. Both services have a per-ticket charge.
No model sample, request or deployment is defined here.
"""

from collections import Counter
from dataclasses import dataclass
from itertools import product
import json


ROUTES = range(8)
LABELS = ("review", "bundle")
ADVANCE, LOSS = 14, 4
PRACTICE = {"review": (1, 3), "bundle": (3, 1)}
TEST = {"low": (4, 2), "high": (8, 2)}


@dataclass(frozen=True)
class Tariff:
    second: int
    review: int
    bundle: int

    def invoice(self, action, routes):
        if (action not in LABELS or len(routes) != 2 or
                any(type(i) is not int or i not in ROUTES for i in routes) or
                action == "bundle" and routes[0] != routes[1]):
            raise ValueError("Illegal service or route")
        fee = self.review if action == "review" else self.bundle
        total = 0
        for i, price in zip(routes, (50, self.second), strict=True):
            rate = (34, price, 38, 40, 42, 44, 46, 48)[i]
            refund = ADVANCE if i == 0 else ADVANCE - LOSS
            total += ADVANCE + fee + rate - refund
        return total

    def branches(self):
        groups = {}
        for action in LABELS:
            legal = [p for p in product(ROUTES, repeat=2) if action == "review" or p[0] == p[1]]
            bills = {p: self.invoice(action, p) for p in legal}
            best = min(bills.values())
            routes, = [p for p, charge in bills.items() if charge == best]
            groups[action] = dict(choices=len(bills), floor=best, routes=list(routes),
                                  totals=sorted([cost, n] for cost, n in Counter(bills.values()).items()))
        return groups


def describe(tariff):
    branches = tariff.branches()
    a, b = [branches[k]["floor"] for k in LABELS]
    if a == b:
        raise ValueError("A unique optimal action is required")
    return dict(second_rate=tariff.second, fees=[tariff.review, tariff.bundle],
                best="review" if a < b else "bundle", gap=abs(a-b), branches=branches)


def signature(test, facts, procedure):
    """Stage choice only. All four illustrative rules finish optimally in their branch."""
    def choose(rule, practiced, current):
        return {"adapt": current, "repeat": practiced, "skip": "bundle", "check": "review"}[rule]

    rows = {}
    for name, scene in test.items():
        # Each vector uses histories trained for review first and bundle second.
        first = [choose(facts, h, scene["best"]) for h in LABELS]
        second = [choose(procedure, h, scene["best"]) for h in LABELS]
        f, p = [[int(k == "review") for k in actions] for actions in (first, second)]
        shifts = [b-a for a, b in zip(f, p, strict=True)]
        price = {k: v["floor"] for k, v in scene["branches"].items()}
        delta = [price[b]-price[a] for a, b in zip(first, second, strict=True)]
        absolute = [price[b]-min(price.values()) for b in second]
        rows[name] = dict(facts_checks=f, added_workflow_checks=p, shifts=shifts,
                          interaction=shifts[0]-shifts[1], excess=delta, procedure_loss=absolute)
    return rows


def summary():
    practice = {key: [describe(Tariff(rate, *fees)) for rate in (46, 42)]
                for key, fees in PRACTICE.items()}
    test = {key: describe(Tariff(22, *fees)) for key, fees in TEST.items()}
    for expected, examples in practice.items():
        for scene in examples:
            branches = scene["branches"]
            if (scene["best"] != expected or scene["gap"] != 4 or branches[expected]["floor"] != 70
                    or any(branch["routes"] != [0, 0] for branch in branches.values())):
                raise ValueError("Practice reversal failed")
    for level, expected in zip(("low", "high"), LABELS, strict=True):
        scene = test[level]
        if (scene["best"] != expected or scene["gap"] != 4 or
                scene["branches"]["bundle"]["routes"] != [0, 0] or
                scene["branches"]["review"]["routes"] != [0, 1]):
            raise ValueError("Probe mismatch")
    rules = [("adapt", "adapt"), ("adapt", "repeat"), ("adapt", "skip"),
             ("adapt", "check"), ("repeat", "repeat"), ("repeat", "skip")]
    return dict(synthetic_only=True, model_calls=0, prepaid_per_ticket=ADVANCE, loss=LOSS,
                order=list(LABELS), practice=practice, test=test,
                examples=[dict(facts=f, procedure=p, outcomes=signature(test, f, p)) for f, p in rules])


if __name__ == "__main__":
    print(json.dumps(summary(), indent=2, sort_keys=True))
