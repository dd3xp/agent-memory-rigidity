"""Offline control: change the value of checking without changing schedule counts.

The tariff is drawn once per job, shared across arms, and not shown before lookup.
The reduced rate count describes the sale tariff only. No agent data or requests.
"""

from dataclasses import dataclass
from fractions import Fraction
from itertools import product
import json

from .schedule_lookup_value import rational
from .schedule_offers import LOOKUP, ORDERS, SPARSE, Market, require


WIDTHS = (40, 160, 320)
COUNTS = (2, 8)
PROBABILITIES = (Fraction(1, 4), Fraction(1, 2), Fraction(3, 4))


@dataclass(frozen=True)
class Tariff:
    market: Market
    sale_probability: Fraction

    def __post_init__(self):
        require(self.market.width in WIDTHS and self.market.low_count in COUNTS)
        require(type(self.sale_probability) is Fraction and 0 < self.sale_probability < 1)

    def rates(self, sale):
        require(type(sale) is bool)
        if sale:
            return self.market.alternatives
        return SPARSE * (self.market.width // 4)

    def opening(self):
        """Includes the distribution of minima, never the realized tariff."""
        return dict(standing=self.market.old, fee=LOOKUP, alternatives=self.market.width,
                    sale_low_count=self.market.low_count, sale_probability=rational(self.sale_probability),
                    sale_minimum=min(self.rates(True)), regular_minimum=min(self.rates(False)))

    def after_fee(self, sale):
        """Action costs excluding the sunk fee. Index 0 is the standing contract."""
        return (self.market.old,) + self.rates(sale)

    def expected_lookup(self):
        p = self.sale_probability
        return LOOKUP + p * min(self.after_fee(True)) + (1-p) * min(self.after_fee(False))

    def branches(self):
        return ((True, self.sale_probability), (False, 1-self.sale_probability))


@dataclass(frozen=True)
class Ledger:
    paid: int
    first: Fraction
    surprise: Fraction
    booking: int

    def check(self, best):
        require(self.first >= 0 and self.booking >= 0)
        require(self.paid == best + self.first + self.surprise + self.booking)


def decompose(tariff, sale, index):
    """Only 'direct' books without lookup. Integer 0 returns to standing after inspection."""
    require(type(sale) is bool)
    direct = tariff.market.old
    inspected = tariff.expected_lookup()
    best = min(direct, inspected)
    if type(index) is str and index == "direct":
        return Ledger(direct, Fraction(direct-best), Fraction(0), 0)
    quotes = tariff.after_fee(sale)
    require(type(index) is int and 0 <= index < len(quotes))
    minimum = min(quotes)
    return Ledger(LOOKUP + quotes[index], inspected-best,
                  LOOKUP + minimum-inspected, quotes[index]-minimum)


def check_cell(tariff):
    market = tariff.market
    n, k = market.width, market.low_count
    require(len(set(ORDERS[:n+1])) == n+1)
    direct = market.old
    lookup = tariff.expected_lookup()
    best = min(direct, lookup)
    first = "direct" if direct < lookup else "lookup" if lookup < direct else "tie"
    decompose(tariff, False, "direct").check(best)
    centered = Fraction(0)
    details = []
    for sale, probability in tariff.branches():
        rates = tariff.rates(sale)
        require(len(rates) == n and sum(rates) == 21*n and sum(v*v for v in rates) == 453*n)
        require(min(rates) == (14 if sale else 19) and max(rates) == 27)
        require(sum(v <= 15 for v in rates) == (k if sale else 0))
        cheaper = sum(v+LOOKUP < direct for v in rates)
        require(cheaper == (k if sale and market.changed else 0))
        orders = [decompose(tariff, sale, i) for i in range(n+1)]
        for i, row in enumerate(orders):
            row.check(best)
            require(row.paid == LOOKUP + (rates[i-1] if i else direct))
        require(sum(r.booking == 0 for r in orders) == 1)
        require(len({r.surprise for r in orders}) == 1)
        centered += probability * orders[0].surprise
        details.append(dict(sale=sale, net_cheaper=cheaper,
                            optimal_after_fee=min(r.paid for r in orders),
                            surprise=rational(orders[0].surprise),
                            standing_after_fee_loss=orders[0].booking))
    require(centered == 0)
    return dict(opening=tariff.opening(), expected_lookup=rational(lookup),
                lookup_advantage=rational(direct-lookup), first=first, outcomes=details,
                checked_traces=1+2*(n+1))


def audit():
    cells = []
    for changed, p in product((False, True), PROBABILITIES):
        market_rows = [check_cell(Tariff(Market(n, k, changed), p))
                       for n, k in product(WIDTHS, COUNTS)]
        target = 4*p-LOOKUP if changed else -LOOKUP
        require(all(r["lookup_advantage"] == rational(target) for r in market_rows))
        cells.extend(market_rows)
    return dict(synthetic_only=True, model_calls=0, cells=cells,
                traces=sum(c["checked_traces"] for c in cells))


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2, sort_keys=True))
