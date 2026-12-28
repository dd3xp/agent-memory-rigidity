"""Descriptive sensitivity from already published, anonymous v64 and v65 counts.

Drop entire histories, not isolated responses. Each cue category can use a
different worst subset. The sum therefore gives a conservative lower bound.
"""
from .awm64_width_overlap import describe
from .rollup_cue_mirrors import CATEGORIES, STATES
from .rollup_cue_public import verify_summary
from .rollup_cue_retest_audit import audit_retest


def _require(ok):
    if not ok:
        raise ValueError("Incompatible history count or bill")


def _marginal(matrix, histories):
    _require(len(matrix) == len(STATES) and all(len(row) == len(STATES) for row in matrix))
    cost = {"higher": 12, "lower": -12, "same": 0}
    invoices = []
    for first, row in zip(STATES, matrix, strict=True):
        for second, n in zip(STATES, row, strict=True):
            _require(type(n) is int and 0 <= n <= histories)
            # Retain only matched deliveries. This is not a price for nondelivery.
            invoices.extend([sum(cost[x] for x in (first, second) if x in cost)]*n)
    _require(len(invoices) == histories)
    return sorted(invoices)


def floor_by_group(mirrors, histories, dropped):
    """Minimum *per category* after dropping k histories from each marginal."""
    _require(type(dropped) is int and 0 <= dropped < histories and set(mirrors) == set(CATEGORIES))
    return {c: sum(_marginal(mirrors[c]["original_by_repriced"], histories)[:histories-dropped])
            for c in CATEGORIES}


def _bounds(summary, label, dropped):
    mirrors = summary["descriptive_mirrors"]["comparisons"][label]
    perf = summary["science"]["differences"][label]
    _require(perf["assigned"] == perf["observed"] == 32 and perf["matched_observed"] == 256)
    _require(sum(floor_by_group(mirrors, 32, 0).values()) == perf["bill_difference"])
    curve = [sum(floor_by_group(mirrors, 32, k).values()) for k in range(32)]
    missing = 256-perf["joint_deliveries"]
    joint_min = max(0, (32-dropped)*8-missing)
    _require(joint_min > 0)
    return dict(full_cost=curve[0], lower_cost=curve[dropped],
                min_joint=joint_min, max_joint=min((32-dropped)*8, perf["joint_deliveries"]),
                category_floors=floor_by_group(mirrors, 32, dropped),
                last_positive=max(k for k, value in enumerate(curve) if value > 0),
                drop_four=curve[4])


def summarize(earlier, later, repeat):
    old = describe(earlier)
    _require(old["histories"] == 32 and old["widths"] == ["2", "8", "16"])
    verify_summary(later)
    _require(later["observed"] == later["assigned"] == 768 and later["unknown"] == 0)
    _require(later["descriptive_mirrors"]["states"] == list(STATES))
    source = earlier["models"]["gemini-3.5-flash-lite"]
    recurrence = audit_retest(repeat, source, later)
    _require(repeat["histories"] == 32 and repeat["repeated_inputs"] == 192)
    affected = old["old_against_best"]
    k, top = affected["affected"]
    _require(k == top)
    full = old["both_stable_best"]
    strict = recurrence["procedure_vs_facts"]
    anchors = affected["counts"][0]
    # At width two the two criteria are nested and have the same count.
    _require(anchors == full["counts"][0] == strict["earlier_loss"] == strict["repeated"])
    _require(anchors == strict["conflicts_among_repeats"]["letter"])
    _require(affected["all_three"][0] == affected["all_three"][1])
    old_again = repeat["choices"]["procedure"]["repriced"]["later"]
    # Both later strict-loss sets are subsets of the same old-choice set.
    _require(old_again == strict["later_loss"] == recurrence["procedure_vs_awm_rule"]["later_loss"])
    _require(anchors <= k and anchors <= old_again <= 32)
    patterns = later["science"]["exact_patterns"]["procedure"]
    _require(sum(patterns.values()) == 32 and not patterns.get("nondelivery", 0))
    return dict(histories=32, dropped=k, remaining=32-k, repeated_anchors=anchors,
                all_width_anchors=affected["all_three"][0],
                repriced_strict_outside=[max(0, old_again-k), min(32-k, old_again-anchors)],
                any_costly_outside_min=max(0, 32-patterns["cheap"]-k),
                controls={a: _bounds(later, "procedure_vs_"+a, k) for a in ("facts", "awm_rule")})
