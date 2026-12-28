"""Pre-outcome supplemental checks for a memory-presence-only explanation of v64.

Use only after authenticated replay. Counts are conditional on three actual
artifacts, and omitted cases never become negative choices. No model client.
"""

from collections import Counter
from fractions import Fraction
from itertools import combinations, product

from . import openness47_design as h
from .awm64_design import ARMS
from .awm64_missing import _index
from .awm64_score import main_score


METHODS = ARMS[1:]
FAMILY = 4  # Two diagnostics on each of two models, even if one lane stops.


def _check(ok):
    if not ok:
        raise ValueError("Invalid exposure comparison")


def _coherence(block):
    # A writer with three observations contributes up to three dependent pairs.
    return sum(3 * sum(x*y for x, y in zip(a, b, strict=True)) - sum(a)*sum(b)
               for a, b in combinations(block, 2))


def _spread(counts):
    return max(counts) - min(counts)


def _assign(k):
    return [bits for bits in product((0, 1), repeat=3) if sum(bits) == k]


def distributions(sizes):
    """Condition on how many positions selected the old plan on each job.

    Independent uniform shuffles of three methods, conditional on facts'
    position, yield equally weighted subsets. Count tied permutations once
    per distinct assignment of the binary outcomes.
    """
    scores, marginal = Counter({0: 1}), Counter({(0, 0, 0): 1})
    varying = 0
    for block in sizes:
        _check(len(block) == 3 and all(type(n) is int and 0 <= n <= 3 for n in block))
        choices = [_assign(n) for n in block]
        per_writer = Counter(_coherence(rows) for rows in product(*choices))
        combined = Counter()
        for subtotal, ways in scores.items():
            for value, weight in per_writer.items():
                combined[subtotal + value] += ways * weight
        scores = combined
        for options in choices:
            # Constant cells add the same amount to all three margins.
            if len(options) == 1:
                continue
            varying += 1
            updated = Counter()
            for (i, j, k), ways in marginal.items():
                for a, b, c in options:
                    updated[i+a, j+b, k+c] += ways
            marginal = updated
    ranges = Counter()
    for totals, weight in marginal.items():
        ranges[_spread(totals)] += weight
    _check(sum(scores.values()) == sum(ranges.values()) == 3**varying)
    _check(sum(t*n for t, n in scores.items()) == 0)
    return scores, ranges


def _reference(score, counts):
    _check(counts[score] > 0)
    tail = Fraction(sum(n for v, n in counts.items() if v >= score), sum(counts.values()))
    adjusted = min(Fraction(1), FAMILY * tail)
    return dict(statistic=score, varying=len(counts) > 1, right=str(tail),
                smallest_right=str(Fraction(counts[max(counts)], sum(counts.values()))),
                bonferroni=str(adjusted), flagged=adjusted <= Fraction(1, 20))


def summarize(blocks):
    """Rows within each block are the three repriced multi-solution widths.

    Each row contains three binary choices in METHODS order. Facts never
    enter the statistics. Do not filter by completion of the current job.
    """
    _check(len(blocks) <= 32)
    for block in blocks:
        _check(len(block) == 3)
        for row in block:
            _check(len(row) == 3 and all(type(b) is int and b in (0, 1) for b in row))
    sizes = [[sum(row) for row in block] for block in blocks]
    splits = [sum(k in (1, 2) for k in block) for block in sizes]
    contributions = list(map(_coherence, blocks))
    totals = [sum(row[j] for block in blocks for row in block) for j in range(3)]
    t, r = distributions(sizes)
    leave_out = [sum(contributions)-value for value in contributions]
    marginal_out = [_spread([n-sum(row[i] for row in block) for i, n in enumerate(totals)])
                    for block in blocks]
    return dict(writers=len(blocks), jobs=3*len(blocks), split_jobs=sum(splits),
                omit_one_coherence=[min(leave_out), max(leave_out)] if leave_out else None,
                omit_one_spread=[min(marginal_out), max(marginal_out)] if marginal_out else None,
                writers_with_two_splits=sum(x >= 2 for x in splits),
                informative_pairs=sum(x*(x-1)//2 for x in splits),
                old_counts=dict(zip(METHODS, totals, strict=True)),
                positive=sum(x > 0 for x in contributions),
                negative=sum(x < 0 for x in contributions),
                tied=contributions.count(0),
                coherence=_reference(sum(contributions), t),
                spread=_reference(_spread(totals), r))


def assess(groups, report, *, unknown, unopened):
    """Require the ledger's full partition and all histories for one lane.

    A paused panel gets coverage only. The complete primary endpoint remains
    the registered comparison to facts on the full assigned roster.
    """
    panel = _index(groups, report["rows"], unknown, unopened)
    eligible = []
    for g, history in zip(groups, report["histories"], strict=True):
        notes = history["notes"]
        _check(g["owner"] == history["owner"] and set(notes) == set(ARMS))
        _check(notes["facts"] is None and all(notes[m] is None or notes[m] for m in METHODS))
        if all(notes[m] is not None for m in METHODS):
            eligible.append(g["owner"])
    widths = h.WIDTHS[1:]
    covered = sum(all((owner, w, True, m) in panel for m in METHODS)
                  for owner in eligible for w in widths)
    result = dict(eligible_writers=len(eligible), eligible_jobs=len(eligible)*len(widths),
                  observed_triplets=covered, unknown=len(unknown), unopened=len(unopened),
                  analysis=None)
    if unknown or unopened:
        return dict(result, status="interrupted")
    official = main_score(groups, report)["joint_memory"]["changed_multi"]
    _check(covered == official["n"] == result["eligible_jobs"])
    if not eligible:
        return dict(result, status="no_support")
    blocks = [[[panel[owner, w, True, m] for m in METHODS] for w in widths] for owner in eligible]
    result["analysis"] = summarize(blocks)
    _check(all(result["analysis"]["old_counts"][m] == official["totals"][m]["old"] for m in METHODS))
    return dict(result, status="complete")


def examples():
    """Balanced method totals can hide writer-specific persistence, and conversely."""
    quiet = ((0, 0, 0),)*3

    def one(m):
        return tuple(int(i == m) for i in range(3))

    return {
        "all_follow_without_disagreement": summarize([((1, 1, 1),)*3]*32),
        "equal_margins_repeated": summarize([(one(i % 3),)*3 for i in range(9)] + [quiet]*23),
        "equal_margins_rotating": summarize([tuple(one(i) for i in range(3))]*9 + [quiet]*23),
        "only_one_split_per_writer": summarize([(one(0), *quiet[1:])]*9 + [quiet]*23),
    }


if __name__ == "__main__":
    import json
    print(json.dumps(examples(), ensure_ascii=True, indent=2, sort_keys=True))
