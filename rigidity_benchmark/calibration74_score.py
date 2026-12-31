"""Descriptive task calibration. Each history contributes once to each comparison."""
from collections import Counter, defaultdict
from itertools import product
from math import comb, sqrt

from . import calibration74_design as d
from .replanning73_score import measures, paired
from .schedule_offers import require


def summary(values):
    # Normal approximation with a paired variance. Exact 95% upper bound if no discordance.
    n = len(values)
    mean = sum(values)/n
    variance = sum((v-mean)**2 for v in values)/(n-1)
    radius = 1.96*sqrt(variance/n)
    return dict(n=n, total=sum(values), mean=mean, signed_counts=dict(Counter(values)),
                approx_interval=[mean-radius, mean+radius] if variance > 0 else None,
                discordance_upper_if_none=1-.05**(1/n) if not any(values) else None)


def sensitivity(n, harm, reverse, alpha=.05):
    """Prospective exact two-sided direction power under independent three-outcome trials."""
    require(0 < harm+reverse <= 1 and min(harm, reverse) >= 0)
    q = harm + reverse
    positive = harm/q
    power = 0.
    for m in range(n+1):
        weight = comb(n, m)*q**m*(1-q)**(n-m)
        tail = 0
        for k in range((m+1)//2):
            tail += comb(m, k)
            if 2*tail/2**m > alpha:
                break
            power += weight*comb(m, k)*(positive**k*(1-positive)**(m-k) +
                                        positive**(m-k)*(1-positive)**k)
    return power


def accounting(plan, audit):
    labels = d.slots(plan)
    totals = defaultdict(Counter)
    for call in audit:
        phase = labels.pop(call["slot"])["phase"]
        attempts = call["physical_attempts"]
        require(call["model"] == plan["model"] and attempts)
        for i, a in enumerate(attempts):
            bucket = totals[phase if i == len(attempts)-1 else "prior_attempts"]
            bucket["calls"] += 1
            bucket["status_" + str(a["status"])] += 1
            for k in ("input_tokens", "output_tokens", "reasoning_tokens"):
                v = a["usage"][k]
                if v is None:
                    bucket[k + "_unknown"] += 1
                else:
                    require(type(v) is int and v >= 0)
                    bucket[k + "_reported"] += v
    require(not labels and sum(r["calls"] for r in totals.values()) <= d.PHYSICAL)
    return dict(totals)


def score(cell, report):
    comparisons = (
        ("joint", ("late", "tariff"), ("early", "direct")),
        ("local_direct", ("late", "direct"), ("early", "direct")),
        ("local_tariff", ("late", "tariff"), ("early", "tariff")),
        ("lookup_early", ("early", "tariff"), ("early", "direct")),
        ("lookup_late", ("late", "tariff"), ("late", "direct")),
    )
    return paired_development(d, cell, report, (22, 22), comparisons)


def paired_development(d, cell, report, optima, comparisons):
    """Shared two-panel gate with a fixed gap of twelve and 32 independent histories."""
    require(d.N == 32 and d.PHYSICAL == 672 and d.LOGICAL == 608)
    plan = d.build(cell)
    rows = {x["slot"]: x for x in report["rows"]}
    require(len(rows) == len(report["rows"]) == d.N*len(d.CONDITIONS))
    strata = defaultdict(list)
    coverage = Counter()
    for g, h in zip(plan["groups"], report["histories"], strict=True):
        require(g["owner"] == h["owner"])
        a, b = d.base.anchors(g)
        coverage["practice_deliveries"] += sum(t["delivered"] for t in h["old"])
        coverage["procedure_present"] += int(h["notes"]["procedure"] is not None)
        for r in g["sequence"]:
            row = rows.pop(r["slot"])
            require(row["owner"] == g["owner"])
            x = row["result"]
            choice = x["plan"]
            require(x["delivered"] == (choice in (a, b)))
            if x["delivered"]:
                require(x["cost"] == optima[r["changed"]] + 12*int((choice == a) == r["changed"]))
            strata[r["width"], r["display"], r["changed"], r["arm"]].append(
                dict(old=int(choice == a), ok=x["delivered"], cost=x["cost"], submitted=choice is not None))
    require(not rows and set(strata) == set(d.CONDITIONS))
    levels, switches = {}, {}
    for tier, display in product(d.LEVELS, d.DISPLAYS):
        block = levels[tier+"_"+display] = {}
        for price, label in enumerate(("original", "changed")):
            left, right = (strata[tier, display, bool(price), arm] for arm in d.ARMS)
            require(len(left) == len(right) == d.N)
            pairs = paired(left, right)
            signs = [int(l["ok"] and r["ok"])*(r["old"]-l["old"])
                     for l, r in zip(left, right, strict=True)]
            block[label] = dict(facts=measures(left, optima[price]), procedure=measures(right, optima[price]),
                                pairs=pairs,
                                net_old_switch_per_assigned=summary(signs))
            switches[tier, display, label] = signs
        block["old_selection_change"] = summary([
            new-old for new, old in zip(switches[tier, display, "changed"],
                                        switches[tier, display, "original"], strict=True)])
        # Development only. Require usability and competent practice before considering separation.
        block["usable"] = (coverage["procedure_present"] >= 28 and coverage["practice_deliveries"] >= 56
                           and all(block[p][arm]["delivered"] >= 28
                                   for p in ("original", "changed") for arm in d.ARMS)
                           and block["changed"]["facts"]["best"] >= 24
                           and all(block["original"][arm]["best"] >= 24 for arm in d.ARMS))
        pair = block["changed"]["pairs"]
        block["candidate"] = (block["usable"] and pair["joint"] >= 26
                              and pair["net_cost"] >= 48 and pair["delta_old"] >= 4
                              and abs(pair["lost_delivery"]-pair["gained_delivery"]) <= 2
                              and abs(block["original"]["pairs"]["delta_old"]) <= 2
                              and block["old_selection_change"]["total"] >= 3)
    contrasts = {}
    for name, x, y in comparisons:
        contrasts[name] = summary([a-b for a,b in zip(switches[x+("changed",)],
                                                       switches[y+("changed",)], strict=True)])
    return dict(learning=dict(coverage), levels=levels, paired_contrasts=contrasts,
                usage=accounting(plan, report["audit"]))


def finalize(results):
    return choose(d, results, ("early_direct", "late_direct", "early_tariff", "late_tariff"))


def choose(d, results, priority):
    require(set(results) == set(d.CELLS))
    eligible = [k for k in priority if all(x["levels"][k]["candidate"] for x in results.values())]
    return dict(study=d.STUDY, cells=results, confirmatory=False,
                shared_candidate=next(iter(eligible), None), decisions=d.N*len(d.CONDITIONS)*len(d.CELLS))
