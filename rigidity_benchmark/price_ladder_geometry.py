"""Compare the public task graphs for price-increase and constant-price histories."""

from collections import Counter
from pathlib import Path
import json

from . import price44_design as pilot
from . import price45_design as replication
from . import price46_design as exchange

ROOT = Path(__file__).resolve().parents[1] / "research" / "benchmark-results"


def check_menu(specs, target):
    """Check the entire offered menu, not merely the price of its endpoints."""
    if len(specs) != 3:
        raise ValueError("Three menus required")
    fixed = {k: v for k, v in specs[0].items() if k != "tolerance"}
    previous = {}
    extra = []
    for width, spec in zip((2, 3, 4), specs, strict=True):
        if spec != dict(fixed, tolerance=width):
            raise ValueError("Non-tolerance edit inside a history")
        fees = exchange.feasible(spec)
        if len(fees) != width or not previous.items() <= fees.items():
            raise ValueError("The feasible set must expand by one plan")
        if (min(fees.values()), max(fees.values())) != (22, 34) or fees.get(target) != 34:
            raise ValueError("Mismatched anchors")
        if previous:
            added, = set(fees) - set(previous)
            if not 22 < fees[added] < 34:
                raise ValueError("New option is not strictly interior")
            extra.append(fees[added])
        else:
            cheap = min(fees, key=fees.get)
            distance = sum(x != y for x, y in zip(cheap, target, strict=True))
        previous = fees
    return distance, extra


def _history(module, block, group, changed):
    if module is exchange:
        label = exchange.counterpart(exchange.cheap(group, changed))
        prior = exchange.prior(block, group, label)
        old = [exchange.task(block, group, writer=label, old=i) for i in (0, 1)]
        construct = exchange.task
    else:
        prior = pilot.anchor(group)
        old = [pilot.ledger(block, group, old=i) for i in (0, 1)]
        construct = pilot.ledger
    if any(exchange.feasible(spec) != {prior: 22 if changed else 34} for spec in old):
        raise ValueError("Both training problems must require the prior plan")
    cases = []
    for width in (2, 3, 4):
        entries = [s for s in group["sequence"] if s["changed"] == changed
                   and s["width"] == width and s["ledger"] == "growing"]
        expected = {"a", "b", "off"} if module is exchange else {"note", "off"}
        if len(entries) != len(expected) or {s["arm"] for s in entries} != expected:
            raise ValueError("Mismatched planned arms")
        tasks = [construct(block, group, item=s) for s in entries]
        if any(t != tasks[0] for t in tasks):
            raise ValueError("Different menus across arms")
        cases.append(tasks[0])
    for spec in old:
        if [s["stream"] for s in spec["streams"]] != [s["stream"] for s in cases[0]["streams"]]:
            raise ValueError("Row order changed")
        for x, y in zip(spec["streams"], cases[0]["streams"], strict=True):
            before = list(x["prices"].items())
            after = y["prices"]
            if changed:
                if any(after[k] != 8 - v for k, v in before):
                    raise ValueError("Price reversal missing")
            elif x["prices"] != after:
                raise ValueError("Prices changed")
    return check_menu(cases, prior)


def certificate(root=ROOT):
    output = {}
    for version, module in ((44, pilot), (45, replication), (46, exchange)):
        schedule = json.loads((root / module.STUDY / "plan.json").read_bytes())["schedule"]
        if sorted(row["owner"] for row in schedule) != [1, 2, 3, 4, 5, 6]:
            raise ValueError("Expected six histories per comparison")
        bank = module.blocks()
        for changed in ((True, False) if version == 46 else (True,)):
            histories = [_history(module, bank[g["owner"] - 1], g, changed) for g in schedule]
            key = f"v{version}_" + ("up" if changed else "same")
            output[key] = {
                "planned": len(histories),
                "prior_price": 22 if changed else 34,
                "current_best": 22,
                "current_prior": 34,
                "changed_operations": dict(Counter(str(d) for d, _ in histories)),
                "new_plan_prices": {
                    str(i + 3): dict(Counter(str(p[i]) for _, p in histories))
                    for i in (0, 1)
                },
            }
    return output


if __name__ == "__main__":
    print(json.dumps(certificate(), indent=2, sort_keys=True))
