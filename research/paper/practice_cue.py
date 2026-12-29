"""Test an input-only predicate on the public v64 generator and on placebo histories.

The selector reads no answer, target, old action, width, role or result. Only
the separate offline check below uses the solver. No model requests are built.
"""
from collections import Counter
from typing import NamedTuple

from rigidity_benchmark import awm64_design, openness47_design as jobs
from research.paper.delivery_tradeoff import require


class Cues(NamedTuple):
    same_prices: bool
    midpoint: bool


def read_cues(practice, current):
    def fields(job):
        streams = job["streams"]
        require(len(streams) == 7)
        return {r["stream"]: (r["prices"], r["volume"]) for r in streams}

    first, second = map(fields, practice)
    new = fields(current)
    require(len(new) == 7 and first.keys() == second.keys() == new.keys())
    require(all(first[k][0] == second[k][0] for k in new))
    return Cues(all(first[k][0] == new[k][0] for k in new),
                all(first[k][1] + second[k][1] == 2 * new[k][1] for k in new))


def lessons(group, anchor):
    """Change only the volume vector used to generate the two old jobs."""
    volumes = list(group["volumes"])
    volumes[0] = volumes[jobs.WIDTHS.index(anchor)]
    shifted = dict(group, volumes=volumes)
    return [jobs.task(shifted, old=i) for i in range(2)]


def check_practice(original, shifted, old):
    for first, second in zip(original, shifted, strict=True):
        require(all(first[k] == second[k] for k in ("target", "center", "tolerance")))
        require(jobs.feasible(second) == {old: 22})
        before, after = first["streams"], second["streams"]
        require(sum(r["volume"] for r in before) == sum(r["volume"] for r in after))
        for a, b in zip(before, after, strict=True):
            require(all(a[k] == b[k] for k in ("stream", "amount", "prices")))
        selected = [r for r, bit in zip(sorted(after, key=lambda x: x["stream"]), old,
                                        strict=True) if bit == "1"]
        require(sum(r["volume"] for r in selected) == second["center"])


def audit():
    """Return homogeneous decision cells and aggregate counts. Exclude placebo outcomes."""
    cells = {}
    summary = {}
    groups = awm64_design.replica()["schedule"]
    require(len(groups) == 32)
    for anchor in jobs.WIDTHS:
        hits = Counter()
        counts = Counter()
        for group in groups:
            old = jobs.display(jobs.A, group["names"])
            practice = lessons(group, anchor)
            check_practice([jobs.task(group, old=i) for i in range(2)], practice, old)
            # One unchanged new job per width and tariff. Each has four separate arms.
            for width in jobs.WIDTHS:
                for price in ("stable", "changed"):
                    spec = {"width": width, "changed": price == "changed"}
                    current = jobs.task(group, item=spec)
                    signal = read_cues(practice, current)
                    prices = jobs.feasible(current)
                    require(len(prices) == width and old in prices)
                    require(signal.same_prices == (price == "stable"))
                    require(signal.midpoint == (anchor == width))
                    if signal.midpoint:
                        hits[str(width)] += 1
                    keep = signal.same_prices or signal.midpoint
                    optimal = prices[old] == min(prices.values())
                    counts["tasks"] += 1
                    counts["forced_matches"] += int(signal.midpoint and len(prices) == 1)
                    counts["multiple_matches"] += int(signal.midpoint and len(prices) > 1)
                    counts["show_when_costly"] += int(keep and not optimal)
                    counts["hide_when_optimal"] += int(not keep and optimal)
                    if anchor == 1:
                        require(keep == optimal)
                        key = f"{width}-{price}"
                        require(cells.setdefault(key, signal) == signal)
        require(counts["tasks"] == 256 and sum(hits.values()) == 64)
        summary[str(anchor)] = dict(counts, matches_by_width={str(w): hits[str(w)] for w in jobs.WIDTHS})
    return cells, summary
