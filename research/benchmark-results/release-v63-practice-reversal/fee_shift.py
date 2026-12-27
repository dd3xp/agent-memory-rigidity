"""Compare the feasible service and dispatch paths in v62 A4 and v63 low.

Run as a module from the repository root. No model data or fitted parameters.
"""

from collections import Counter
from itertools import product
import json

from rigidity_benchmark import assigned_advance as prior
from rigidity_benchmark.advance62_design import CELLS
from rigidity_benchmark.practice_fees import ADVANCE, LOSS, TEST, Tariff


def compare():
    mode, paid, loss = CELLS["A4"]
    assert (mode, paid, loss) == ("original", 0, LOSS)
    assert prior.ADVANCE == ADVANCE and prior.FEE == 2
    assert TEST["low"] == (4, 2)
    menu = prior.menu(mode)
    table = {}
    for k in (0, 1, 2):
        new = Tariff(22, prior.FEE+k, k)
        rows = {}
        for check, service in ((True, "review"), (False, "bundle")):
            expected = set(prior.actions(check))
            old_bills = {p: sum(prior.charge(menu, loss, paid, check, p)) for p in expected}
            bills = {}
            for routes in product(range(8), repeat=2):
                try:
                    bills[routes] = new.invoice(service, routes)
                except ValueError:
                    if routes in expected:
                        raise
            assert bills.keys() == old_bills.keys()
            changes = Counter(bills[p]-old_bills[p] for p in expected)
            assert changes == {2*k: len(expected)}
            best = min(bills.values())
            winners = [pair for pair in bills if bills[pair] == best]
            assert winners == ([(0, 1)] if check else [(0, 0)])
            rows[service] = dict(paths=len(expected), minimum=best, deltas=dict(changes))
        assert rows["bundle"]["minimum"]-rows["review"]["minimum"] == 4
        table[k] = rows
    return dict(per_ticket_shared_fee=table, comparison="v62 A4 vs v63 low",
                intermediate_1_is_synthetic=True, complete_bills_only=True)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run the check with assertions enabled")
    print(json.dumps(compare(), indent=2, sort_keys=True))
