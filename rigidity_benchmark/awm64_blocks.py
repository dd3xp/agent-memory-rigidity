"""Auxiliary writer-block diagnostics for the v64 primary contrast, per model."""

from collections import Counter

from . import openness47_design as h
from .awm64_design import ARMS
from .awm64_score import indexed, main_score
from .openness47_score import verify
from .schedule_offers import require


def resampled_totals(deltas):
    """Empirical draws with replacement. Count every ordered writer resample exactly."""
    counts = Counter(deltas)
    weights = Counter({0: 1})
    for _ in deltas:
        following = Counter()
        for subtotal, repetitions in weights.items():
            for delta, count in counts.items():
                following[subtotal + delta] += repetitions * count
        weights = following
    require(sum(weights.values()) == len(deltas) ** len(deltas))
    return weights


def _percentile(weights, fortieths):
    cumulative = 0
    cutoff = fortieths * sum(weights.values())
    for value in sorted(weights):
        cumulative += weights[value]
        if 40 * cumulative >= cutoff:
            return value
    raise ValueError("Empty resample distribution")


def block_summary(deltas):
    require(len(deltas) == 32 and all(type(v) is int and -3 <= v <= 3 for v in deltas))
    net = sum(deltas)
    weights = resampled_totals(deltas)
    require(sum(x*n for x, n in weights.items()) == net * sum(weights.values()))
    direction = 1 if net > 0 else -1
    remaining = abs(net)
    lost = 0
    for value in sorted((x * direction for x in deltas), reverse=True):
        if remaining <= 0:
            break
        remaining -= value
        lost += 1
    return dict(net=net, assigned=96, writers=len(deltas),
                writers_to_erase_direction=lost, omit_one_n=93,
                omit_one_range=[net-max(deltas), net-min(deltas)],
                empirical_middle_95=[_percentile(weights, q) for q in (1, 39)],
                constant=len(weights) == 1)


def primary_blocks(groups, report):
    """Keep the registered endpoint. Missing submissions and incomplete jobs stay distinct."""
    official = main_score(groups, report)["assigned"]
    multi = official["changed_multi"]
    deltas = {arm: [] for arm in ARMS[1:]}
    for group, _, raw in indexed(groups, report):
        old = h.display(h.A, group["names"])
        counts = Counter()
        for width in h.WIDTHS[1:]:
            job = h.task(group, item=dict(width=width, changed=True))
            for arm, row in raw[width, True].items():
                rating = verify(row, job)
                chose_old = row["plan"] == old
                if chose_old:
                    require(rating["delivered"] and rating["regret"] == 12)
                counts[arm] += int(chose_old)
        for arm in deltas:
            deltas[arm].append(counts[arm]-counts["facts"])
    require(multi["n"] == 96)
    output = {}
    for arm, values in deltas.items():
        pair = multi["versus_facts"][arm]
        summary = block_summary(values)
        directions = official["wide_minus_two"][arm]["net_by_writer"]
        require(directions == dict(plus=sum(v > 0 for v in values), minus=sum(v < 0 for v in values),
                                   tie=values.count(0)))
        net = summary["net"]
        require(net == pair["to_old"] - pair["from_old"])
        # Absent plans only. A submitted but infeasible plan is an observed non-old choice.
        facts, memory = (multi["totals"][key] for key in ("facts", arm))
        bounds = [net-facts["absent"], net+memory["absent"]]
        require(-96 <= bounds[0] <= net <= bounds[1] <= 96)
        direct = 12 * (pair["optimal_to_old"] - pair["old_to_optimal"])
        output[arm] = dict(summary, absent_plan_extremes=bounds, jointly_delivered=pair["joint"],
                           direct_bill_gap=direct, remaining_bill_gap=pair["excess"]-direct)
    return output
