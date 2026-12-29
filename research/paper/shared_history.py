"""Sensitivity to clustering three decisions on one practice history.

Compare finite reweightings of the public tables. This is not an independence
assumption about the observed replies or a trial of a memory delivery service.
"""
from collections import Counter
from fractions import Fraction
from itertools import product
import json
from math import prod

from rigidity_benchmark.awm64_width_overlap import describe
from research.paper.forced_accounts import SOURCE, accounts, require
from research.paper.selective_memory import CHANGED_MULTI, PENALTY, F, P


def cost_changes(complete, key):
    """Count observed changes from facts to self in a repriced multi-solution cell."""
    panel = complete["scientific"]["assigned"]["cells"][key]
    pair = panel["versus_facts"][P]
    facts, memory = (panel["totals"][a] for a in (F, P))
    a, b, facts_only, self_only, failed, self_failed = complete["game_bills"][key][P]
    require(panel["n"] == pair["n"] == memory["delivered"] == 32)
    require(facts["absent"] == memory["absent"] == 0)
    require(facts_only == self_failed == 0 and pair["joint"] == facts["delivered"])
    # A switch from optimum to expensive old costs exactly 12. Any residual
    # charge reduction is identified only because at most one lower bill exists.
    jumps = pair["optimal_to_old"]
    require(pair["higher"] == jumps and pair["lower"] in (0, 1))
    lower, rejects = pair["lower"], 32 - pair["joint"]
    require(rejects in (0, 1) and 0 <= jumps + lower <= pair["joint"])
    require(a + failed == facts["price"] and b + self_only == memory["price"])
    remainder = b - a - 12 * jumps
    counts = Counter({0: pair["joint"] - jumps - lower, 12: jumps})
    if lower:
        require(remainder in range(-12, 0, 2))
        counts[remainder] += 1
    else:
        require(remainder == 0)
    if rejects:
        increment = self_only - failed - PENALTY
        require(increment < 0)
        counts[increment] += 1
    else:
        require(self_only == failed == 0)
    require(counts.total() == 32)
    require(sum(d * n for d, n in counts.items()) ==
            memory["price"] - facts["price"] - PENALTY * rejects)
    return counts


def independent(histograms):
    """One uniform index in each width, allowing coincidences. Keep integer weights."""
    distribution = Counter()
    for picks in product(*(h.items() for h in histograms)):
        distribution[sum(d for d, _ in picks)] += prod(n for _, n in picks)
    return distribution


def strict_pairings(count, left, right, both, excluded):
    """Count triples of distinct histories. Two specified widths must switch.

    The remaining width can use any history except its negative-cost cases.
    If such a case already supplies a jump in one of the first two slots,
    excluding that history a second time would undercount the third choices.
    """
    base = (left * right - both) * (count - len(excluded) - 2)
    return base + sum(i * right + j * left - 2 * i * j for i, j in excluded)


def distinct_risk(summary, costs, triple):
    """Bounds from the three marginals, their overlaps and the signs of residuals."""
    a, b, c = summary["counts"]
    ab, ac, bc = (summary[k][0] for k in ("low_mid", "low_high", "mid_high"))
    require(all(summary[k][0] == summary[k][1] for k in ("low_mid", "low_high", "mid_high")))
    distinct = a * b * c - ab * c - ac * b - bc * a + 2 * triple
    edges = ((a, b, c, ab, ac, bc), (a, c, b, ac, ab, bc), (b, c, a, bc, ab, ac))
    lower = upper = -2 * distinct  # each triple contributes to all three pairs
    for fields, hist in zip(edges, reversed(costs), strict=True):
        x, y, z, xy, xz, yz = fields
        require(hist[12] == z and all(d <= -2 or d in (0, 12) for d in hist))
        # Number of jumps in the first two widths among non-jump third slots.
        both = xy - triple
        sizes = {(1, 1): both, (1, 0): x - xz - both, (0, 1): y - yz - both}
        sizes[0, 0] = 32 - z - sum(sizes.values())
        require(min(sizes.values()) >= 0)
        negatives = sum(n for d, n in hist.items() if d < 0)
        slots = sorted(Counter(sizes).elements(), key=lambda t: t[0] * y + t[1] * x - 2 * t[0] * t[1])
        require(len(slots) == 32 - z and negatives <= len(slots))
        lower += strict_pairings(32, x, y, xy, slots[:negatives])
        upper += strict_pairings(32, x, y, xy, slots[len(slots) - negatives:])
    require(0 <= distinct <= lower <= upper <= 32 * 31 * 30)
    return dict(draws=32 * 31 * 30, triple=distinct, strictly_worse_count_bounds=[lower, upper])


def risk(summary, costs, margin):
    """Use only overlap counts. Three jumps cost 36, at most one costs at most 12."""
    require(len(costs) == 3 and margin == 22)
    require(summary["counts"] == [c[12] for c in costs])
    low, high = summary["all_three"][0], summary["at_least_two"][1]
    require(summary["all_three"] == [low, low] and summary["at_least_two"] == [high, high])
    sample = independent(costs)
    n = prod(c.total() for c in costs)
    require(n == sample.total() == 32**3 and all(max(c) == 12 for c in costs))
    triple = sample[36]
    bad = sum(count for d, count in sample.items() if d > margin)
    tied = sample[margin]
    mean = Fraction(sum(d * count for d, count in sample.items()), n)
    require(mean == sum(Fraction(sum(d * count for d, count in c.items()), 32) for c in costs))
    require(Fraction(bad, n) < Fraction(low, 32))
    return dict(
        loss_saved_before_extra_shows=margin,
        distinct_histories=distinct_risk(summary, costs, low),
        same_history=dict(draws=32, triple=low, strictly_worse_count_bounds=[low, high]),
        independent_draws=dict(draws=n, triple=triple, strictly_worse=bad, tied=tied),
        mean_loss_added_all_three=str(mean),
        mean_loss_relative_to_facts_all_three=str(mean - margin),
        shared_over_independent_triple_ratio=str(Fraction(low, 32) / Fraction(triple, n)),
    )


def three_one():
    """No cross-width recurrence is possible even if the one missing reply is harmful."""
    data = json.loads((SOURCE / "three-window-aggregates.json").read_bytes())
    cells = data["methods"][P]["by_setting"]
    observed = [cells[k]["n"] for k in CHANGED_MULTI]
    for key in CHANGED_MULTI:
        require(cells[key]["memory_old"] == cells[key]["optimal_to_old"] == 0)
    require(observed == [31, 32, 32])
    return dict(observed=sum(observed), missing=1, observed_switches=0,
                max_if_completed=1, max_in_two_or_more_widths=0)


def calculate():
    data = json.loads((SOURCE / "main-aggregates.json").read_bytes())
    overlap = describe(data)
    require(overlap == json.loads((SOURCE / "width-overlap.json").read_bytes()))
    complete = data["models"]["gemini-3.5-flash-lite"]
    costs = [cost_changes(complete, k) for k in CHANGED_MULTI]
    ledger, _ = accounts()["3.5"]
    # Relative to facts throughout, the midpoint rule replaces just the two
    # single-solution cells by self. Leave all other decisions fixed.
    margin = sum(row[F].paid - row[P].paid + PENALTY * (row[F].missed - row[P].missed)
                 for s, row in ledger.items() if s.startswith("1-"))
    return dict(kind="v64_reweighting_no_new_responses", penalty=PENALTY,
                gemini35=risk(overlap["old_against_best"], costs, margin),
                gemini31=three_one())


if __name__ == "__main__":
    print(json.dumps(calculate(), indent=2, sort_keys=True))
