"""Whole-history cost sensitivity from anonymous v64 frequency tables only."""

from collections import Counter
from fractions import Fraction
import json
from typing import NamedTuple

from research.paper.bill_warning import adverse, interval, layouts
from research.paper.delivery_tradeoff import main_panels, require
from research.paper.forced_accounts import SOURCE
from research.paper.selective_memory import CHANGED_MULTI, F, P
from research.paper.shared_history import cost_changes


class Bin(NamedTuple):
    switches: int
    extra_deliveries: int
    fee_gap: int

    def loss_gap(self, penalty):
        return self.fee_gap - self.extra_deliveries * penalty


def allocate(counts, events):
    """Split a frequency bin at each saving. Never spend the same width twice."""
    if not events:
        totals = Counter()
        for (_, group), n in counts.items():
            require(n > 0)
            totals[group] += n
        yield totals
        return
    (width, saving, extra), *remaining = events
    for key, n in counts.items():
        occupied, group = key
        if occupied & width:
            continue
        updated = Bin(group.switches, group.extra_deliveries + extra, group.fee_gap - saving)
        nxt = counts.copy()
        if n == 1:
            del nxt[key]
        else:
            nxt[key] -= 1
        nxt[occupied | width, updated] += 1
        yield from allocate(nxt, remaining)


def distributions(raw):
    """Each anonymous table sums to 32 histories, each covering three widths."""
    current = main_panels(raw)["changed"]
    delta = current[P] - current[F]
    model = raw["models"]["gemini-3.5-flash-lite"]
    switches, _, feasible = layouts(raw)
    # The earlier bill ledger isolates the three savings relative to using
    # facts. Use unpenalized fees here and charge missing delivery only once.
    events = adverse([cost_changes(model, k) for k in CHANGED_MULTI])
    require([model["game_bills"][key][P][3:5] for key in CHANGED_MULTI]
            == [[22, 24], [22, 26], [0, 0]])
    unique = set()
    for table in feasible:
        start = Counter()
        for (harm, old), n in table.items():
            k = harm.bit_count()
            start[old, Bin(k, 0, 12 * k)] += n
        for counts in allocate(start, events):
            require(counts.total() == 32)
            require([sum(n for b, n in counts.items() if b.switches == k)
                     for k in range(4)] == switches)
            require(sum(b.fee_gap * n for b, n in counts.items()) == delta.bill)
            require(sum(b.extra_deliveries * n for b, n in counts.items()) == -delta.unfilled)
            unique.add(tuple(sorted(counts.items())))
    require(unique and delta.bill > 0 and delta.unfilled < 0)
    return [dict(items) for items in sorted(unique)], delta


def directions(tables, penalty):
    """Order of a triple: higher loss with self, equal, lower loss with self."""
    require(penalty >= 0)
    triples = set()
    for t in tables:
        worse = sum(n for b, n in t.items() if b.loss_gap(penalty) > 0)
        better = sum(n for b, n in t.items() if b.loss_gap(penalty) < 0)
        triples.add((worse, sum(t.values()) - worse - better, better))
    return sorted(triples)


def bounds(triples):
    return {k: interval(col) for k, col in
            zip(("worse", "tied", "better"), zip(*triples, strict=True), strict=True)}


def whole_history_balance(tables, delta):
    """All local sign changes occur at a ratio of integer charges to delivery count."""
    cutoffs = sorted({Fraction(b.fee_gap, b.extra_deliveries)
                      for t in tables for b in t if b.extra_deliveries and b.fee_gap >= 0})
    require(cutoffs and all(c.denominator == 1 for c in cutoffs))
    batch = Fraction(delta.bill, -delta.unfilled)
    require(batch.denominator == 1)
    # 100 is a round illustration above the 98-unit batch tie.
    knots = sorted({0, 100, *map(int, cutoffs), int(batch)})
    # Test the exact ties, every open interval, and the last unbounded interval.
    probes = [*knots, knots[-1] + 1]
    probes += [Fraction(a + b, 2) for a, b in zip(knots, knots[1:])]
    summary = {
        str(k): dict(batch_loss_gap=delta.at(k), **bounds(directions(tables, k)))
        for k in knots
    }
    return dict(batch_tie=int(batch), local_ties=list(map(int, cutoffs)), scenarios=summary,
                minimum_worse_minus_better=min(w - b for x in probes
                                               for w, _, b in directions(tables, x)))


def drop_one(tables, delta):
    """Set the weight of one three-order history to zero. Keep every original result."""
    groups = {}
    for b in {b for t in tables for b in t}:
        fee = delta.bill - b.fee_gap
        gain = -delta.unfilled - b.extra_deliveries
        require(fee > 0 and gain >= 0)
        groups.setdefault(b.extra_deliveries, set()).add((fee, gain))
    result = {}
    for removed, values in sorted(groups.items()):
        gains = {x for _, x in values}
        require(len(gains) == 1)
        remaining = gains.pop()
        fees = interval(c for c, _ in values)
        require(not remaining or all(c % remaining == 0 for c in fees))
        result[str(removed)] = dict(
            remaining_extra_deliveries=remaining,
            remaining_fee_gap=fees,
            finite_tie=[c // remaining for c in fees] if remaining else None,
        )
    return result


def describe(tables, delta):
    def count(test):
        return interval(sum(n for b, n in t.items() if test(b)) for t in tables)

    return dict(
        study="v64_gemini35_changed_multi_procedure_minus_facts",
        histories=32, orders=96,
        fee_gap=delta.bill, extra_deliveries=-delta.unfilled,
        histories_with_extra_delivery_by_minimum_switches={
            str(k): count(lambda b: b.extra_deliveries and b.switches >= k) for k in range(4)
        },
        **whole_history_balance(tables, delta),
        drop_one_by_extra_deliveries_removed=drop_one(tables, delta),
    )


def calculate():
    data = json.loads((SOURCE / "main-aggregates.json").read_bytes())
    return describe(*distributions(data))


if __name__ == "__main__":
    print(json.dumps(calculate(), indent=2, sort_keys=True))
