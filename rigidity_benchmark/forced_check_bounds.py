"""Finite support of forced-check savings from two closed, aggregate-only studies."""

from dataclasses import dataclass
from itertools import product
import json
from pathlib import Path

from . import search60_design as lookup
from . import timing61_design as timing
from .inspection_timing import FEE, PRICES
from .schedule_offers import require


BASE = Path(__file__).resolve().parents[1]/"research/benchmark-results"
FOLDER = BASE/"identification-controls/forced-check-bounds"
DIRECT = "direct"
STAGED = "waive"


@dataclass(frozen=True)
class Menu:
    original: int
    kept: int
    all_prices: tuple
    restricted: tuple

    def edits(self, constrained):
        best = min(self.all_prices)
        choices = self.restricted if constrained else self.all_prices
        return {(int(price == best), self.original-price) for price in choices}


def support(menus, skipped, constrained):
    """Process a menu at most once, leaving voluntary checks alone."""
    require(0 <= skipped <= len(menus))
    reachable = {(0, 0, 0)}
    for menu in menus:
        edits = menu.edits(constrained)
        reachable |= {(q+1, k+hit, saving+increment)
                      for q, k, saving in reachable if q < skipped
                      for hit, increment in edits}
    return {(k, value) for q, k, value in reachable if q == skipped}


def describe(points, gap):
    rows = []
    for k in sorted({hits for hits, _ in points}):
        values = {cost for hits, cost in points if hits == k}
        low, high = min(values), max(values)
        rows.append(dict(optimal_after=k, saving=[low, high], gap_to_facts=[gap-high, gap-low],
                         can_save=high > 0, must_save=low > 0, tie_possible=0 in values,
                         can_tie_facts=gap in values))
    return rows


def gate(plan, key):
    menus = []
    for g in plan["schedule"]:
        jobs = [r for r in g["sequence"] if r["mode"] == "gate" and
                key == 'gate-{}-{}'.format('changed' if r["changed"] else 'stable', r["fee"])]
        require(len(jobs) == 2)
        r = jobs[0]
        (old, original), rest = lookup.options(g, r)
        require(lookup.options(g, jobs[1]) == ((old, original), rest))
        require(len(rest) == 7 and all(x != old for x, _ in rest))
        alternative = tuple(rate+r["fee"] for _, rate in rest)
        kept = original+r["fee"]
        menus.append(Menu(original, kept, (kept, *alternative), alternative))
    return menus


def assigned(plan, key):
    loss = int(key.split("-")[-1])
    require(all(sum(r["start"] == "assigned" and r["lost"] == loss and
                    timing.prices(r) == PRICES and timing.initial(r) == ("stage:0",)
                    for r in g["sequence"]) == 2 for g in plan["schedule"]))
    def bill(i, j):
        return PRICES[0][i]+PRICES[1][j]+2*FEE+loss*((i != 0)+(j != 0))
    original = PRICES[0][0]+PRICES[1][0]
    unrestricted = tuple(bill(i, j) for i, j in product(range(8), repeat=2))
    stable = tuple(bill(0, j) for j in range(8))
    return [Menu(original, bill(0, 0), unrestricted, stable)]*len(plan["schedule"])


def analyze(menus, cell, field):
    n = len(menus)
    require(n == 8 and cell["pairs"]["joint"] == n)
    p = cell["procedure"]
    if field == STAGED:
        require(p["old_both"] == p[field] and p["final_gap"] == 0)
    require(len({(m.original, m.kept, min(m.all_prices)) for m in menus}) == 1)
    skipped = p[field]
    require(skipped > 0)
    m = menus[0]
    require(p["completed_cost"] == m.original*skipped + min(m.all_prices)*(n-skipped))
    gap = p["completed_cost"] - cell["facts"]["completed_cost"]
    require(gap == cell["pairs"]["joint_gap"])
    def ranges(constrained):
        return describe(support(menus, skipped, constrained), gap)
    return dict(candidates=n, edited=skipped, charged_before=m.original, best_checked=min(m.all_prices),
                actual_gap=gap, saving_if_kept=skipped*(m.original-m.kept),
                restricted_rule="switch" if field == DIRECT else "retain_stable",
                all_deliveries=ranges(False), restricted_deliveries=ranges(True))


def study(source, prefix, make, field):
    def load(file):
        return json.loads((BASE/source.STUDY/file).read_bytes())
    plan = load("plan.json")
    source.allowed_slots(plan)
    return {k: analyze(make(plan, k), cell, field)
            for k, cell in load("aggregates.json")["cells"].items() if k.startswith(prefix)}


def summary():
    data = {**study(lookup, "gate-", gate, DIRECT), **study(timing, "assigned-", assigned, STAGED)}
    require(len(data) == 6)
    return dict(model_calls=0, post_hoc=True, conditioned_on_delivery=True, cells=data)


if __name__ == "__main__":
    print(json.dumps(summary(), indent=2, sort_keys=True))
