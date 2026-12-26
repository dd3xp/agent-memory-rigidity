"""Numerical control for a change in posted quotes with identical complete-plan charges.

Uses only the public v46 task bank and schedule. No histories or model outcomes are read.
"""
from collections import Counter
from copy import deepcopy
from itertools import product
import json
from pathlib import Path

from .price46_design import ORDERS, PLANS, STUDY, blocks, feasible, task

ROOT = Path(__file__).resolve().parents[1]/"research"/"benchmark-results"
RECORD = ROOT/"identification-controls"/"equivalent-quotes"/"control.json"


def _rows(ledger):
    rows = sorted(ledger["streams"], key=lambda row: row["stream"])
    if [r["stream"] for r in rows] != list("ABCDEFG"):
        raise ValueError("Expected every named stream exactly once")
    for r in rows:
        if set(r["prices"]) != set(ORDERS) or any(type(t) is not int or not 1 <= t <= 7
                                                 for t in r["prices"].values()):
            raise ValueError("Invalid quote")
    return rows


def _pairs(ledger):
    return [tuple(row["prices"][key] for key in ORDERS) for row in _rows(ledger)]


def _apply(ledger, shifts):
    out = deepcopy(ledger)
    for row, shift in zip(_rows(out), shifts, strict=True):
        row["prices"] = {name: n+shift for name, n in row["prices"].items()}
    _rows(out)
    return out


def twins(ledger):
    """Use the unique pair preserving column histograms and unordered within-row pairs.

    Label the first version by increasing the first altered row in name order. Exchanging
    the two price columns then keeps the same row shifts in both regimes.
    """
    prices = _pairs(ledger)
    if any(a+b != 8 for a, b in prices) or sorted(a-4 for a, _ in prices) != list(range(-3, 4)):
        raise ValueError("Unexpected source geometry")
    by_price = (0, -1, 2, 0, -2, 1, 0)
    shifts = [by_price[a-1] for a, _ in prices]
    if next(value for value in shifts if value) < 0:
        shifts = [-s for s in shifts]
    return _apply(ledger, shifts), _apply(ledger, [-s for s in shifts])


def _totals(pairs):
    return tuple(sum(row[int(i)] for row, i in zip(pairs, bits, strict=True)) for bits in PLANS)


def _hist(pairs):
    return Counter(price for row in pairs for price in row)


def _margins(pairs):
    columns = tuple(tuple(sorted(c)) for c in zip(*pairs, strict=True))
    rows = tuple(sorted(tuple(sorted(r)) for r in pairs))
    return columns, rows


def _nonprice(ledger):
    return dict(ledger, streams=[{k: v for k, v in r.items() if k != "prices"} for r in ledger["streams"]])


def verify(ledger, left, right):
    if not _nonprice(ledger) == _nonprice(left) == _nonprice(right):
        raise ValueError("Nonprice field or display order changed")
    base, x, y = map(_pairs, (ledger, left, right))
    if _margins(x) != _margins(y) or sum(a != b for a, b in zip(x, y)) != 4:
        raise ValueError("Unbalanced displays")
    if _totals(base) != _totals(x) or _totals(base) != _totals(y):
        raise ValueError("Changed charge on at least one complete plan")
    choices = feasible(ledger)
    if not choices == feasible(left) == feasible(right):
        raise ValueError("Changed feasible set or optimal plan")
    return len(choices)


def shift_space(ledger):
    """All centered-board equivalents inside the 1..7 price range, including identity."""
    base = _pairs(ledger)
    options = [range(1-min(row), 8-max(row)) for row in base]
    compatible = [s for s in product(*options) if sum(s) == 0]
    boards = [[(a+d, b+d) for (a, b), d in zip(base, s)] for s in compatible]
    margins = Counter(map(_margins, boards))
    return dict(equal_totals=len(compatible), same_histogram_as_source=sum(_hist(b) == _hist(base) for b in boards),
                margin_classes=len(margins), matched_twins=sum(n*(n-1)//2 for n in margins.values()))


def qualification():
    schedule = json.loads((ROOT/STUDY/"plan.json").read_bytes())["schedule"]
    bank = blocks()
    if sorted(g["owner"] for g in schedule) != list(range(1, 7)):
        raise ValueError("Incomplete public bank")
    source_rows = []
    for g in schedule:
        b = bank[g["owner"]-1]
        for arm in ("a", "b"):
            for i in range(2):
                source_rows.append(("old", 1, task(b, g, writer=arm, old=i)))
        for width in (1, 2, 3, 4):
            for changed in (False, True):
                item = dict(ledger="growing", width=width, changed=changed)
                source_rows.append(("held_out", width, task(b, g, item=item)))
    summary = Counter()
    for label, expected, source in source_rows:
        if verify(source, *twins(source)) != expected:
            raise ValueError("Unexpected number of valid plans")
        summary[label] += 1
    # All 72 have the same spread multiset. Signs and order cannot affect the count.
    space = shift_space(source_rows[0][2])
    if space != dict(equal_totals=195, same_histogram_as_source=1, margin_classes=194, matched_twins=1):
        raise ValueError("Price space drift")
    return dict(offline_only=True, model_calls=0, schedule_source=STUDY,
                source_job_counts=dict(summary), equivalent_boards=len(source_rows)*2,
                altered_prices_per_pair=8, rows_per_pair=4, expected_range=[1, 7],
                comparisons_to_source=2*len(PLANS)*len(source_rows), centered_board=space,
                first_example_by_stream=dict(zip(("source", "plus", "minus"),
                                                  map(_pairs, (source_rows[0][2], *twins(source_rows[0][2]))))))


if __name__ == "__main__":
    if json.loads(json.dumps(qualification())) != json.loads(RECORD.read_bytes()):
        raise ValueError("Control changed")
    print("Reproduced the equivalent-quote design without model access.")
