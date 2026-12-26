"""Post-run tables for complete v47 schedules. Never export individual actions or workflows."""
from collections import Counter
from math import comb

from .openness47_design import WIDTHS
from .openness47_score import summarize


def _average(total, n):
    return total / n if n else None


def _lower(hits, n):
    if not hits:
        return 0.0
    lo, hi = 0.0, 1.0
    for _ in range(60):
        p = (lo + hi) / 2
        tail = sum(comb(n, k) * p**k * (1-p)**(n-k) for k in range(hits, n+1))
        if tail < 0.025:
            lo = p
        else:
            hi = p
    return hi


def conditional_interval(positive, negative):
    """Exact 95% interval for the positive fraction among nonzero writers only."""
    n = positive + negative
    return [_lower(positive, n), 1-_lower(negative, n)] if n else None


def _aggregate_cell(cell, pairs):
    n = cell["n"]
    if n != len(pairs):
        raise ValueError("Wrong cell denominator")
    both = [p for p in pairs if p["joint"]]
    a = [p["outcomes"]["procedure"] for p in pairs]
    f = [p["outcomes"]["facts"] for p in pairs]
    saved = sum(x["delivered"] and not y["delivered"] for x, y in zip(a, f, strict=True))
    lost = sum(y["delivered"] and not x["delivered"] for x, y in zip(a, f, strict=True))
    added, avoided = (sum(p["delta"] == sign for p in pairs) for sign in (1, -1))
    if (len(both) != cell["joint"] or added-avoided != cell["net"]
            or len(both)+saved != cell["totals"]["procedure"]["delivered"]
            or len(both)+lost != cell["totals"]["facts"]["delivered"]):
        raise ValueError("Inconsistent matches")
    regret = {arm: sum(p["outcomes"][arm]["regret"] for p in both)
              for arm in ("facts", "procedure")}
    difference = regret["procedure"]-regret["facts"]
    if difference != cell["cost"]:
        raise ValueError("Joint excess costs disagree")
    return dict(
        width=cell["width"], changed=cell["changed"], n=n, arms=cell["totals"],
        delivery=dict(both=len(both), procedure_only=saved, facts_only=lost,
                      neither=n-len(both)-saved-lost),
        old_choice=dict(procedure_only=added, facts_only=avoided, net=cell["net"],
                        difference=_average(cell["net"], n)),
        joint_spending=dict(pairs=len(both), regret=regret, difference=difference,
                            old_component=cell["old_cost"], other_component=difference-cell["old_cost"],
                            mean_difference=_average(difference, len(both)),
                            procedure_more=sum(p["cost"] > 0 for p in both),
                            facts_more=sum(p["cost"] < 0 for p in both),
                            equal=sum(p["cost"] == 0 for p in both)))


def _price_response(width, stable, changed):
    # A is forced for successful width-1 jobs. No avoidable spending is inferred there.
    if len(stable) != len(changed):
        raise ValueError("Tariff denominators differ")
    net = sum(p["delta"] for p in changed) - sum(p["delta"] for p in stable)
    return dict(width=width, n=len(changed), changed_minus_stable_net=net,
                changed_minus_stable_difference=_average(net, len(changed)))


def aggregate(plan, report):
    """Count every admitted history, even when no further submission succeeds."""
    score = summarize(plan, report)
    enrollment = report["enrollment"]
    n = sum(x["admitted"] for x in enrollment)
    prior = Counter(x["wins"] for x in enrollment)
    primary = score["registered"]
    groups = {(w, flag): [] for w in WIDTHS for flag in (False, True)}
    for pair in score["comparisons"]:
        groups[pair["width"], pair["changed"]].append(pair)
    if any(len(rows) != n for rows in groups.values()) or primary["histories"] != n:
        raise ValueError("Incomplete assigned experiment")
    cells = [_aggregate_cell(c, groups[c["width"], c["changed"]]) for c in score["cells"]]
    response = [_price_response(w, groups[w, False], groups[w, True]) for w in WIDTHS]
    index = {(c["width"], c["changed"]): c["old_choice"]["net"] for c in cells}
    contrasts = {label: index[16, flag] - index[2, flag]
                 for flag, label in ((False, "stable"), (True, "changed"))}
    counts = primary["counts"]
    if (sum(counts) != n or sum(i*c for i, c in zip(range(-2, 3), counts, strict=True))
            != contrasts["changed"]):
        raise ValueError("Unmatched primary numerator")
    valid = sum(h["note"] is not None for h in report["histories"])
    return dict(
        enrollment=dict(attempted=len(enrollment), deliveries_0_1_2=[prior[k] for k in range(3)],
                        valid_writes=valid, admitted=n, matched_pairs=8*n, evaluations=16*n),
        primary=dict(**primary, conditional_positive_ci95=conditional_interval(
            primary["positive"], primary["negative"])),
        cells=cells, price_response=response,
        descriptive=dict(stable_net_16_minus_2=contrasts["stable"],
                         changed_net_16_minus_2=contrasts["changed"],
                         tariff_interaction=_average(contrasts["changed"]-contrasts["stable"], n)))
