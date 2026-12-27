"""Assigned-deposit comparability on every allowed continuation. No model data."""

from itertools import product
import json

from .inspection_timing import ADVANCE, FEE, PRICES, ROUTES


OLD, OTHER = 0, 7
STATES = ("original", "one_ticket", "equal")
LOSSES = (4, 10)


def menu(mode):
    n = STATES.index(mode)
    rates = [list(a) for a in PRICES]
    for sheet in rates[:n]:
        sheet[OTHER] = sheet[OLD]
    return tuple(tuple(s) for s in rates)


def exchange(i):
    return OTHER if i == OLD else OLD if i == OTHER else i


def actions(inspect):
    return product(ROUTES, repeat=2) if inspect else ((i, i) for i in ROUTES)


def charge(prices, loss, paid, inspect, choices):
    """Full invoice per ticket including the original advance."""
    if (paid not in (OLD, OTHER) or type(inspect) is not bool or loss not in LOSSES
            or type(choices) is not tuple or len(choices) != 2 or not all(i in ROUTES for i in choices)
            or (not inspect and choices[0] != choices[1])):
        raise ValueError("Unknown assignment, refund or illegal split")
    return tuple(row[i] + FEE*inspect + loss*(i != paid)
                 for row, i in zip(prices, choices, strict=True))


def continuation(prices, loss, paid):
    result = {}
    for inspect in (True, False):
        paths = {p: charge(prices, loss, paid, inspect, p) for p in actions(inspect)}
        bills = {p: sum(invoice) for p, invoice in paths.items()}
        best = min(bills.values())
        result["inspect" if inspect else "waive"] = dict(
            paths=len(paths), best=best, remaining=best-2*ADVANCE,
            winners=[list(p) for p, value in bills.items() if value == best])
    return result


def audit(mode, loss):
    prices = menu(mode)
    left = continuation(prices, loss, OLD)
    right = continuation(prices, loss, OTHER)
    failures = {}
    for inspect in (True, False):
        differences = []
        for pair in actions(inspect):
            flipped = tuple(map(exchange, pair))
            a = charge(prices, loss, OLD, inspect, pair)
            b = charge(prices, loss, OTHER, inspect, flipped)
            differences.append(tuple(x-y for x, y in zip(a, b, strict=True)))
        failures["inspect" if inspect else "waive"] = dict(
            compared=len(differences), different_tickets=sum(v != (0, 0) for v in differences),
            different_total=sum(sum(v) != 0 for v in differences))
    equivalent = all(row["different_tickets"] == 0 for row in failures.values())
    if equivalent != (mode == "equal"):
        raise ValueError("Unexpected matching of entire subtrees")
    if equivalent:
        for name in ("inspect", "waive"):
            mapped = [list(map(exchange, p)) for p in left[name]["winners"]]
            if sorted(mapped) != sorted(right[name]["winners"]):
                raise ValueError("Best feasible paths must map to one another")
    return dict(menu=mode, loss=loss, prepaid_old=left, prepaid_other=right,
                comparisons=failures, equivalent=equivalent)


def summary():
    return dict(model_calls=0, synthetic=True, advance=ADVANCE, inspection_fee=FEE,
                menus={k: [list(v) for v in menu(k)] for k in STATES},
                checks=[audit(mode, loss) for mode, loss in product(STATES, LOSSES)])


if __name__ == "__main__":
    print(json.dumps(summary(), indent=2, sort_keys=True))
