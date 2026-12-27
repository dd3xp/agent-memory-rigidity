"""Test which shared order labels preserve the v26–v33 paired comparisons.

Only the final materialized order followed by an executed publish can vary.
Reconstruct admissible commands with order_fields before scoring. The export
contains aggregate witnesses only. This post hoc audit makes no model calls.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from itertools import combinations
from math import comb
from pathlib import Path

from . import order_fields as fields
from .runner import load

ROOT = Path("research/benchmark-results")
CONTROLS = Path("identification-controls")
BINS = (-2, -1, 0, 1, 2)


def partitions(prefix="0"):
    """Each new symbol must be the next unused digit, removing relabelings."""
    if len(prefix) == 4:
        yield prefix
        return
    for digit in range(int(max(prefix)) + 2):
        yield from partitions(prefix + str(digit))


CODES = tuple(partitions())


@dataclass(frozen=True)
class Contribution:
    """The fixed design supplies the weights. The code sees only the mismatch."""
    observed: int
    feasible: tuple
    weights: tuple

    def __post_init__(self):
        if (len(self.weights) != 4 or self.observed not in self.feasible
                or not set(self.feasible) <= set(range(4))):
            raise ValueError("Invalid mismatch support")

    @classmethod
    def fixed(cls, score):
        # A constant contributes no edges for any label assignment.
        return cls(0, (0,), (score,) * 4)

    def scores(self, code):
        return {self.weights[i] for i in self.feasible if code[i] == code[self.observed]}

    def conflicts(self):
        for i, j in combinations(sorted(self.feasible), 2):
            if self.weights[i] != self.weights[j]:
                yield i, j


def group_units(folder, v, entry):
    """Preserve assignment units and exclusions, even for zero contributions."""
    plan = load(folder / "plan.json")
    actions = load(folder / "actions.json")
    paths = load(folder / "analysis/paths.json")
    qualified = {a["owner"] for a in actions["enrolled"] if a["staged"]}
    rebuilt = {row["slot"]: row for row in entry["witnesses"]}
    units = defaultdict(list)
    reuse = defaultdict(dict)
    for group in plan["schedule"]:
        if v == 30 and not set(group["sources"]) <= qualified:
            continue
        owner = group["owner"]
        for row in group["sequence"]:
            if v == 29:
                if row["kind"] in ("tolerated", "critical"):
                    price = 0 if row["kind"] == "tolerated" else 12288
                    out = paths[row["slot"]]
                    flags = reuse[owner, row["width"]]
                    flags[row["arm"], row["kind"]] = out["delivered"] and out["work"] == price
                continue
            definition = fields.term(v, owner, row)
            if definition is None:
                continue
            key, weights = definition
            witness = rebuilt.get(row["slot"])
            if witness is None:
                units[key].append(Contribution.fixed(0))
            else:
                units[key].append(Contribution(
                    witness["observed"], tuple(witness["feasible"]),
                    tuple(weights.get(i, 0) for i in range(4)),
                ))
    for key, flags in reuse.items():
        if len(flags) != 4:
            raise ValueError("Incomplete pair of worlds")
        units[key].append(Contribution.fixed(fields.joint(flags)))
    expected = {29: 1, 32: 4}.get(v, 2)
    if len(units) != entry["units"] or any(len(rows) != expected for rows in units.values()):
        raise ValueError("Lost an assignment unit or contribution")
    return list(units.values())


def histograms(supports):
    """Keep one reachable signed histogram per (net, absolute ones, absolute twos).

    Identical keys have identical swap laws and possible extensions. Process one
    whole swap unit at a time, including units with no variability or zero score.
    """
    states = {(0, 0, 0): (0,) * len(BINS)}
    for choices in supports:
        levels = sorted(set(choices))
        if not levels or not set(levels) <= set(BINS):
            raise ValueError("Empty or unsupported unit support")
        more = {}
        for (net, a, b), hist in states.items():
            for d in levels:
                key = net + d, a + (abs(d) == 1), b + (abs(d) == 2)
                if key not in more:
                    h = list(hist)
                    h[d + 2] += 1
                    more[key] = tuple(h)
        states = more
    return states


@lru_cache(maxsize=None)
def tail(net, a, b):
    """Count both tails, including ties. Zero units cancel from the fraction."""
    numerator = sum(
        comb(a, i) * comb(b, j)
        for i in range(a + 1) for j in range(b + 1)
        if abs(2 * i - a + 2 * (2 * j - b)) >= abs(net)
    )
    return Fraction(numerator, 2 ** (a + b))


def at_net(states, net, observed_p):
    """Sharp bounds after additionally revealing the observed signed total."""
    witnesses = {}
    for (s, a, b), hist in states.items():
        if s == net:
            witnesses.setdefault(tail(s, a, b), hist)
    if Fraction(observed_p) not in witnesses:
        raise ValueError("Released sign test missing from completion set")

    def endpoint(p):
        hist = witnesses[p]
        delta = [d for d, n in zip(BINS, hist) for _ in range(n)]
        if sum(delta) != net or fields.swaps(delta) != p:
            raise ValueError("Invalid signed witness")
        return dict(p=str(p), histogram=list(hist))

    return dict(distinct_p=len(witnesses), low=endpoint(min(witnesses)), high=endpoint(max(witnesses)))


def split_ok(edges, code):
    return all(code[i] != code[j] for i, j in edges)


def audit_study(folder, v, entry):
    units = group_units(folder, v, entry)
    rows = [row for group in units for row in group]
    edges = Counter(pair for row in rows for pair in row.conflicts())
    actual_edges = {pair for row in rows for pair in row.conflicts() if row.observed in pair}
    three_way = sum(len(row.scores("0000")) == 3 for row in rows)
    net = entry["net"]
    observed_p = entry["two_sided_p"]
    codes = {}
    for code in CODES:
        choices = [fields.combine(row.scores(code) for row in group) for group in units]
        states = histograms(choices)
        nets = sorted({s for s, _, _ in states})
        earlier = {"0000": "none", "0123": "full"}.get(code, code)
        if earlier in entry["support"] and nets != entry["support"][earlier]:
            raise ValueError("Inconsistent with earlier support")
        actual = split_ok(actual_edges, code)
        if actual != (nets == [net]):
            raise ValueError("Observed label check disagrees with attainable totals")
        codes[code] = dict(
            nets=nets, realized=actual, universal=split_ok(edges, code),
            at_released_net=at_net(states, net, observed_p),
        )
    full = codes["0123"]["at_released_net"]
    if full["distinct_p"] != 1 or full["low"]["p"] != observed_p:
        raise ValueError("Full order does not recover registered test")
    return dict(
        decisions=entry["decisions"], published_rebuilds=entry["final_rebuilds"],
        units=len(units), denominator=entry["denominator"], net=net, two_sided_p=observed_p,
        conflict_counts={f"{i:02b}/{j:02b}": n for (i, j), n in sorted(edges.items())},
        three_distinct_scores=three_way, codes=codes,
    )


def synthesize(root=ROOT):
    fresh = fields.synthesize(root)
    if fresh != load(root / CONTROLS / "order-fields/evidence.json"):
        raise ValueError("Reconstructed state graphs disagree with released witnesses")
    studies = {v: audit_study(root / entry["study"], int(v), entry)
               for v, entry in fresh["studies"].items()}
    shared = {}
    for mode in ("realized", "universal"):
        valid = [c for c in CODES if all(r["codes"][c][mode] for r in studies.values())]
        size = min(len(set(c)) for c in valid)
        shared[mode] = dict(minimum_symbols=size, codes=valid)
    return dict(model_calls=0, post_hoc=True, mismatch_order=["00", "01", "10", "11"],
                histogram_bins=list(BINS), partitions=list(CODES), shared=shared, studies=studies)


if __name__ == "__main__":
    result = synthesize()
    if result != load(ROOT / CONTROLS / "order-labels/bounds.json"):
        raise SystemExit("Order label audit mismatch")
    print("verified 8 studies and 15 partitions")
