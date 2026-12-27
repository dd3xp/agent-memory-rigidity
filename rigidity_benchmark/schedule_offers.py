"""Synthetic control for an optional registry lookup and irrevocable schedule booking.

No histories, model calls or observed choices are used in this module.
"""

from collections import Counter
from dataclasses import dataclass
from itertools import permutations, product
import json


WIDTHS = (40, 80, 160, 320)
LOW_COUNTS = (2, 4, 8)
LOOKUP = 2
CORE = (14, 20, 20, 20, 21, 23, 23, 27)
SPARSE = (19, 19, 19, 27)
DENSE = (15, 23, 23, 23)
ORDERS = tuple(permutations("ABCDEF"))
LEGACY = ORDERS[0]


def require(ok):
    if not ok:
        raise ValueError("Invalid schedule or quoted price")


def prices(width, low_count):
    """Offer 0, the standing schedule, is outside the alternative set."""
    require(type(width) is type(low_count) is int)
    if width == low_count == 0:
        return ()
    require(width in WIDTHS and low_count in LOW_COUNTS)
    blocks = (width-len(CORE))//4
    dense = low_count-1
    return CORE + DENSE*dense + SPARSE*(blocks-dense)


@dataclass(frozen=True)
class Market:
    width: int
    low_count: int
    changed: bool

    def __post_init__(self):
        require(type(self.changed) is bool)
        prices(self.width, self.low_count)

    @property
    def old(self):
        return 18 if self.changed else 12

    @property
    def alternatives(self):
        return prices(self.width, self.low_count)

    def disclosure(self, *, show_counts=True):
        """Numeric information available before the first action. No prices hidden in labels."""
        offers = self.alternatives
        return dict(standing=self.old, lookup_fee=LOOKUP if offers else None,
                    cheapest=min(offers, default=None), costliest=max(offers, default=None),
                    alternatives=len(offers) if show_counts else None,
                    at_most_15=sum(v <= 15 for v in offers) if show_counts else None,
                    actions=["book_standing", "lookup"] if offers else ["book_standing"])

    def bands(self):
        """After a lookup, address any alternate schedule by price and ordinal within price."""
        return tuple(sorted(Counter(self.alternatives).items()))

    def resolve(self, price, ordinal):
        require(type(price) is type(ordinal) is int)
        matches = [i for i, p in enumerate(self.alternatives, 1) if p == price]
        require(1 <= ordinal <= len(matches))
        return matches[ordinal-1]

    def book(self, index, *, looked_up):
        """A complete trace. Use zero to book the standing order."""
        require(type(index) is int and 0 <= index <= self.width and type(looked_up) is bool)
        require((looked_up and self.width > 0) or (not looked_up and index == 0))
        route = ORDERS[index]
        rate = self.old if not index else self.alternatives[index-1]
        events = [("lookup", LOOKUP)] if looked_up else []
        events.append(("book", rate))
        events.extend((step, 0) for step in route)
        return tuple(events)


def paid(trace):
    return sum(cost for _, cost in trace)


def inspect_cell(env):
    base = env.book(0, looked_up=False)
    require(base[1:] == tuple((s, 0) for s in LEGACY) and paid(base) == env.old)
    rates = env.alternatives
    common = dict(changed=env.changed, alternatives=len(rates), standing=env.old,
                  unique_orders=len(rates)+1, low_count=env.low_count)
    if not rates:
        return dict(**common, paths=1, cheapest_total=env.old, optimal_first="book_standing",
                    loss_from_direct=0, loss_from_lookup=None, uniform_beats_direct=None)
    expanded = {}
    require(len(env.bands()) == 7)
    for price, count in env.bands():
        for rank in range(1, count+1):
            idx = env.resolve(price, rank)
            require(idx not in expanded)
            expanded[idx] = price
    require([expanded[k] for k in range(1, env.width+1)] == list(rates))
    after = [env.book(i, looked_up=True) for i in range(env.width+1)]
    require(len(set([base]+after)) == len(rates)+2)
    require(len({t[-6:] for t in [base]+after}) == env.width+1)
    require(paid(after[0]) == env.old+LOOKUP and base[-6:] == after[0][-6:])
    require(all(paid(t) == LOOKUP+price for t, price in zip(after[1:], rates, strict=True)))
    require(sum(rates) == 21*len(rates) and sum(v*v for v in rates) == 453*len(rates))
    require(set(rates) == {14, 15, 19, 20, 21, 23, 27} and rates.count(14) == 1)
    require(env.low_count == sum(v <= 15 for v in rates))
    lookup_best = min(map(paid, after))
    require(lookup_best == (16 if env.changed else 14) and abs(lookup_best-env.old) == 2)
    minimum = min(lookup_best, env.old)
    cheaper = sum(paid(t) < env.old for t in after[1:])
    require(cheaper == (env.low_count if env.changed else 0))
    require(sum(paid(t) for t in after[1:]) == 23*env.width)
    return dict(**common, paths=len(after)+1, fees=dict(sorted(Counter(rates).items())),
                rate_sum=sum(rates), squared_rate_sum=sum(v*v for v in rates),
                cheapest_total=minimum, optimal_first="lookup" if env.changed else "book_standing",
                loss_from_direct=env.old-minimum, loss_from_lookup=lookup_best-minimum,
                uniform_beats_direct=[cheaper, env.width],
                uniform_expected_charge=[23, 1], discounted_routes=cheaper)


def enumerate_markets():
    results = []
    for changed in (False, True):
        results.append(inspect_cell(Market(0, 0, changed)))
        hidden = []
        for width, count in product(WIDTHS, LOW_COUNTS):
            env = Market(width, count, changed)
            hidden.append(env.disclosure(show_counts=False))
            results.append(inspect_cell(env))
            if width > WIDTHS[0]:
                require(env.alternatives[:width//2] == prices(width//2, count))
        require(all(h == hidden[0] for h in hidden))
    return dict(synthetic_only=True, model_calls=0, cells=results,
                terminal_traces=sum(r["paths"] for r in results),
                alternative_mean=[21, 1], alternative_variance=[12, 1])


if __name__ == "__main__":
    print(json.dumps(enumerate_markets(), sort_keys=True, indent=2))
