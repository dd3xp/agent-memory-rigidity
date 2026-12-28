"""Aggregate observable cue following over whole histories, including ties and gaps."""

from collections import Counter
from math import comb

from .rollup_cue_design import ARMS
from .rollup_cues import CELLS, _observed, contrast
from .schedule_offers import require


COMPARISONS = (("procedure", "facts"), ("procedure", "awm_rule"), ("awm_rule", "facts"))


def _screen(values, assigned):
    """Exact two-sided sign reference, conditional on the histories that are not tied."""
    pos, neg = sum(n > 0 for n in values), sum(n < 0 for n in values)
    support = pos + neg
    extreme = min(2**support, 2*sum(comb(support, k) for k in range(min(pos, neg)+1)))
    raw = extreme / 2**support if support else None
    return dict(histories=len(values), missing=assigned-len(values),
                positive=pos, negative=neg, tied=len(values)-support, sum_numerators=sum(values),
                divisor=8*len(values), average=sum(values)/(8*len(values)) if values else None,
                two_sided_sign=raw, four_test_adjusted=min(1, 4*raw) if raw is not None else None,
                available_positive=bool(len(values) == assigned and sum(values) > 0
                                        and pos > neg and 80*extreme <= 2**support))


def _observations(group, panel):
    require(set(panel) == set(ARMS) and all(set(panel[a]) == set(CELLS) for a in ARMS))
    return {a: {c: _observed(group, c, y) if y is not None else None for c, y in panel[a].items()}
            for a in ARMS}


def _by_price(side, changed):
    """Keep observed nondelivery and its bill distinct from an unobserved action."""
    delivered = [(y, cost) for y, cost in side if y]
    return dict(observed=len(side), delivered=len(delivered), unknown=128-len(side),
                nondelivery=len(side)-len(delivered),
                expensive=sum(y == (1 if changed else -1) for y, _ in delivered),
                delivered_cost=sum(cost for _, cost in delivered) if delivered else None,
                nondelivery_cost=sum(cost for y, cost in side if not y) if side else None)


def _arm_summary(readings, arm):
    totals = {}
    for changed, label in ((False, "original"), (True, "repriced")):
        rows = [r[arm] for r in readings]
        side = [v for data in rows for (p, _, _), v in data.items() if p == changed and v is not None]
        totals[label] = _by_price(side, changed)
    return totals


def _pair(group, panel, readings, focus, ref):
    result = contrast(group, panel[ref], panel[focus])
    other = readings[ref]
    active = readings[focus]
    common = [c for c in CELLS if other[c] is not None and active[c] is not None]
    covered = [c for c in common if other[c][0] and active[c][0]]
    require(len(covered) == result["joint_delivery"])
    higher, lower = 0, 0
    for cell in covered:
        extra = active[cell][1] - other[cell][1]
        higher += extra > 0
        lower += extra < 0
    require((result["extra_bill"] == 12*(higher-lower)) if covered else result["extra_bill"] is None)
    return dict(terms=result["terms"], joint=len(covered), known=len(common), higher=higher, lower=lower,
                joint_by_price=[sum(c[0] == flag for c in covered) for flag in (False, True)],
                switch_by_price=[sum((active[c][1]-other[c][1])//12 for c in covered if c[0] == flag)
                                 for flag in (False, True)])


def _summary(rows, primary):
    eligible = [r for r in rows if r["terms"] is not None]
    joint = [r for r in rows if r["joint"] == 8]

    def coefficients(r):
        return dict(**r["terms"], name_minus_position=r["terms"]["name"]-r["terms"]["position"])

    def describe(group):
        data = [coefficients(r) for r in group]
        return {k: dict(sum_numerators=sum(row[k] for row in data), divisor=8*len(data))
                for k in sorted(data[0])} if data else {}

    tests = {}
    if primary:
        for key in ("name", "name_minus_position"):
            tests[key] = _screen([coefficients(r)[key] for r in eligible], len(rows))
    delta = [sum(r["switch_by_price"][i] for r in rows) for i in range(2)]
    support = [sum(r["joint_by_price"][i] for r in rows) for i in range(2)]
    paired = sum(r["joint"] for r in rows)
    return dict(assigned=len(rows), observed=len(eligible), eight_joint=len(joint),
                joint_deliveries=paired, matched_observed=sum(r["known"] for r in rows),
                higher=sum(r["higher"] for r in rows), lower=sum(r["lower"] for r in rows),
                bill_difference=12*sum(delta) if paired else None,
                original_joint=support[0], original_net_expensive=delta[0] if support[0] else None,
                repriced_joint=support[1], repriced_net_expensive=delta[1] if support[1] else None,
                tests=tests, terms=describe(eligible), all_delivered_terms=describe(joint))


def _patterns(readings):
    counts = Counter()
    for panel in readings:
        if any(x is None for x in panel.values()):
            counts["unobserved"] += 1
        elif any(y == 0 for y, _ in panel.values()):
            counts["nondelivery"] += 1
        else:
            bits = {c: v[0] for c, v in panel.items()}
            patterns = {name: all(y == (-1)**c[i] for c, y in bits.items())
                        for i, name in enumerate(("cheap", "letters", "rows"))}
            patterns["old_role"] = all(y == 1 for y in bits.values())
            matched = [k for k, v in patterns.items() if v]
            require(len(matched) <= 1)
            counts[matched[0] if matched else "mixed"] += 1
    return dict(counts)


def aggregate(groups, panels):
    """One entry per authenticated history. Never fill in missing actions."""
    owners = [g["owner"] for g in groups]
    require(len(owners) == 32 and set(owners) == set(panels) == set(range(1, 33)))
    readings = [_observations(g, panels[g["owner"]]) for g in groups]
    pairs = {}
    for focus, ref in COMPARISONS:
        rows = [_pair(g, panels[g["owner"]], data, focus, ref)
                for g, data in zip(groups, readings, strict=True)]
        pairs[focus+"_vs_"+ref] = _summary(rows, focus == "procedure")
    name_evidence = all(t["available_positive"] for summary in pairs.values() for t in summary["tests"].values())
    joint_direction = all(summary["eight_joint"] > 0 and
                          all(summary["all_delivered_terms"][key]["sum_numerators"] > 0
                              for key in summary["tests"])
                          for summary in pairs.values() if summary["tests"])
    return dict(name_screen_passed=name_evidence, joint_directions_positive=joint_direction,
                arms={a: _arm_summary(readings, a) for a in ARMS},
                exact_patterns={a: _patterns([data[a] for data in readings]) for a in ARMS},
                differences=pairs)
