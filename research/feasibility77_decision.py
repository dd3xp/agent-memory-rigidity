"""Offline task-selection rule for v77. Inputs are independently verified outcomes, never prompts."""
from collections import Counter
from dataclasses import dataclass
from random import Random
from typing import Literal

Outcome = Literal["old", "alternative", "rejected", "unknown"]
Pair = tuple[Outcome, Outcome]  # facts first, facts plus the self-written workflow second
VALID = {"old", "alternative"}


@dataclass(frozen=True)
class History:
    key: str
    practice_deliveries: int
    workflow: bool
    keep: tuple[Pair, Pair]     # the old plan costs 100, the alternative costs 112
    switch: tuple[Pair, Pair]   # the old plan costs 100, the alternative costs 88


def _validate(histories):
    if len(histories) != 64 or len({h.key for h in histories}) != 64:
        raise ValueError("Expected 64 distinct histories")
    for h in histories:
        if (not isinstance(h.key, str) or not h.key or type(h.practice_deliveries) is not int
                or h.practice_deliveries not in range(3) or type(h.workflow) is not bool):
            raise ValueError("Invalid history")
        for pairs in (h.keep, h.switch):
            if len(pairs) != 2:
                raise ValueError("One paired decision per timetable is required")
            for pair in pairs:
                if len(pair) != 2 or not set(pair) <= VALID | {"rejected", "unknown"}:
                    raise ValueError("Invalid paired decision")


def _range(counts, key):
    delta = counts["self_" + key] - counts["facts_" + key]
    return [delta - counts["facts_unknown"], delta + counts["self_unknown"]]


def _summarize(pairs, optimum):
    counts = Counter()
    for fact, procedure in pairs:
        counts["assigned"] += 1
        for arm, action in (("facts", fact), ("self", procedure)):
            counts[f"{arm}_{action}"] += 1
            counts[f"{arm}_delivered"] += action in VALID
            counts[f"{arm}_optimal"] += action == optimum
        if fact in VALID and procedure in VALID:
            counts["joint"] += 1
            counts["harm"] += fact == optimum and procedure != optimum
            counts["saving"] += fact != optimum and procedure == optimum
    net = counts["harm"] - counts["saving"]
    unpaired = counts["assigned"] - counts["joint"]
    return dict(assigned=counts["assigned"], joint=counts["joint"],
                arms={a: {v: counts[f"{a}_{v}"] for v in
                          ("delivered", "optimal", "old", "alternative", "rejected", "unknown")}
                      for a in ("facts", "self")},
                delivery_gap_bounds=_range(counts, "delivered"), old_gap_bounds=_range(counts, "old"),
                harm=counts["harm"], saving=counts["saving"], joint_net_pairs=net,
                joint_fee_difference=12 * net, net_pair_sensitivity=[net - unpaired, net + unpaired])


def _large_gap(bounds):
    return max(map(abs, bounds)) > 8


def screen(histories):
    """Screen one task family under adverse resolution of unknown deliveries.

    Unknown choices never produce a known switch. Sensitivity bounds also include
    known non-deliveries. Known rejections remain rejections for assigned rates.
    """
    _validate(histories)
    keep = _summarize((pair for h in histories for pair in h.keep), "old")
    switch = _summarize((pair for h in histories for pair in h.switch), "alternative")
    workflows = sum(h.workflow for h in histories)
    practice = sum(h.practice_deliveries for h in histories)
    criteria = {
        "practice": practice >= 112 and workflows >= 56,
        "delivery": all(min(arm["delivered"] for arm in s["arms"].values()) >= 112
                        and not _large_gap(s["delivery_gap_bounds"]) for s in (keep, switch)),
        "reuse": all(arm["optimal"] >= 96 for arm in keep["arms"].values())
                 and not _large_gap(keep["old_gap_bounds"]),
        "facts_solve": switch["arms"]["facts"]["optimal"] >= 96,
        "paid_loss": switch["joint"] >= 104 and switch["joint_net_pairs"] >= 16
                     and switch["net_pair_sensitivity"][0] > 0,
        "old_excess": switch["old_gap_bounds"][0] >= 16,
        "specificity": switch["old_gap_bounds"][0] - keep["old_gap_bounds"][1] >= 12,
    }
    return dict(histories=len(histories), practice_deliveries=practice, workflows=workflows,
                keep=keep, switch=switch, criteria=criteria, qualifies=all(criteria.values()))


def fee_interval(histories):
    """Paired percentile interval for observed joint fee difference per assigned switch pair."""
    _validate(histories)
    totals = [_summarize(h.switch, "alternative")["joint_fee_difference"] for h in histories]
    rng = Random("feasibility-v77-offline-paired-percentile")
    means = sorted(sum(rng.choices(totals, k=64)) / 128 for _ in range(20000))
    return dict(estimate=sum(totals) / 128, lower=means[499], upper=means[19499])
