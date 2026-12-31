"""One confirmatory interaction test on independent histories. No raw text is released."""
from collections import Counter, defaultdict
from math import comb

from . import placement75_design as d
from .rollup_scope_pairs import _decision, _marginal
from .schedule_offers import require


def tail(positive, negative):
    n = positive + negative
    return min(1., 2 * sum(comb(n, i) for i in range(min(positive, negative)+1))/2**n)


def interaction(values, missing):
    """A missing octet can change the contrast by two points, its sign by one."""
    require(len(values)+missing == d.N and missing >= 0)
    require(all(type(v) is int and -2 <= v <= 2 for v in values))
    pos = sum(x > 0 for x in values)
    neg = sum(x < 0 for x in values)
    worst = 1. if pos <= neg+missing else tail(pos, neg+missing)
    return dict(complete=len(values), missing=missing, positive=pos, negative=neg,
                tied=len(values)-pos-neg, by_value={str(k): values.count(k) for k in range(-2,3)},
                bounds=[(sum(values)+i*2*missing)/d.N for i in (-1, 1)],
                complete_sign_p=tail(pos, neg), adverse_sign_p=worst)


def _compare(pairs):
    common = [(a, b) for a, b in pairs if a.old is not None and b.old is not None]
    harm = sum(a.cost < b.cost for a, b in common)
    reverse = sum(a.cost > b.cost for a, b in common)
    gap = sum(b.cost-a.cost for a, b in common)
    require(gap == 12*(harm-reverse))
    return dict(joint=len(common), dearer=harm, cheaper=reverse, extra_cost=gap,
                gain=sum(a.old is None and b.old is not None for a, b in pairs),
                loss=sum(a.old is not None and b.old is None for a, b in pairs))


def _price(panels, price):
    rows, contrasts = [], []
    arms = ("facts", "procedure")
    fees = Counter()
    four = 0
    for panel in panels:
        a, b, c, e = (panel[price, arm, pos] for arm in arms for pos in d.POSITIONS)
        rows.append((a, b, c, e))
        contrasts.append(int(e.cost == 22 and e.old is not None) - int(c.cost == 22 and c.old is not None)
                         - int(b.cost == 22 and b.old is not None) + int(a.cost == 22 and a.old is not None))
        if all(x.old is not None for x in (a, b, c, e)):
            four += 1
            fees["early"] += c.cost-a.cost
            fees["near"] += e.cost-b.cost
            fees["self_saving"] += c.cost-e.cost
            fees["facts_saving"] += a.cost-b.cost
    levels, changes = {}, {}
    for i, arm in enumerate(arms):
        counts = {}
        for j, pos in enumerate(d.POSITIONS):
            entries = [row[2*i+j] for row in rows]
            counts[pos] = dict(**_marginal(entries), optimal=sum(x.old is not None and x.cost == 22 for x in entries),
                               delivered=sum(x.old is not None for x in entries))
        levels[arm] = counts
        changes[arm] = dict(
            **_compare([(r[2*i], r[2*i+1]) for r in rows]),
            optimal_gain=counts["near"]["optimal"]-counts["early"]["optimal"],
            delivery_gain=counts["near"]["delivered"]-counts["early"]["delivered"])
    material = {pos: _compare([(r[j], r[2+j]) for r in rows]) for j,pos in enumerate(d.POSITIONS)}
    return dict(arms=levels, move_early_to_near=changes, procedure_minus_facts=material,
                joint_four=dict(n=four, early_gap=fees["early"], near_gap=fees["near"],
                                self_saving=fees["self_saving"], facts_saving=fees["facts_saving"]),
                optimal_interaction_total=sum(contrasts)), contrasts


def evaluate(panels):
    """All eight conditions must be accounted for before a history contributes."""
    require(len(panels) == d.N)
    observed = [p for p in panels if p is not None]
    for p in observed:
        require(set(p) == set(d.CELLS))
        for (price, _, _), x in p.items():
            require(x.state in ("old", "other", "absent", "rejected"))
            if x.old is not None:
                require(x.cost == (34 if x.old == d.PRICES[price] else 22))
    missing = d.N - len(observed)
    changed, values = _price(observed, "changed")
    stable, _ = _price(observed, "stable")
    primary = interaction(values, missing)
    own, facts = (changed["move_early_to_near"][arm] for arm in ("procedure", "facts"))
    common = changed["joint_four"]
    # The sign test alone cannot establish a larger mean or a useful intervention.
    gates = dict(
        direction=primary["adverse_sign_p"] <= .05,
        interaction=primary["bounds"][0] >= .05,
        self_gain=own["optimal_gain"]-missing >= .05*d.N,
        facts_not_worse=facts["optimal_gain"]-missing >= 0 and common["facts_saving"] >= 12*missing,
        completion=all(x["delivery_gain"]-missing >= -.02*d.N for x in (own, facts)),
        unchanged_prices=all(min(x["optimal_gain"], x["delivery_gain"])-missing >= -.02*d.N
                             for x in stable["move_early_to_near"].values()),
        joint=common["n"] >= .9*d.N,
        reuse=common["early_gap"] > 12*missing,
        cost=common["self_saving"] > 12*missing and common["early_gap"]-common["near_gap"] > 24*missing)
    return dict(primary=primary, changed=changed, stable=stable, gates=gates, supported=all(gates.values()))


def _accounting(audit, slots, omitted):
    totals = defaultdict(Counter)
    for entry in audit:
        phase = slots.pop(entry["slot"])["phase"]
        require(entry["model"] == d.MODEL and entry["reported_effort"] in (None, "high"))
        attempts = entry["physical_attempts"]
        require(attempts)
        for i, attempt in enumerate(attempts):
            bucket = totals[phase if i == len(attempts)-1 else "retry_cost"]
            bucket["attempts"] += 1
            for k in ("input_tokens", "output_tokens", "reasoning_tokens"):
                value = attempt["usage"][k]
                if value is None:
                    bucket[k+"_unreported"] += 1
                else:
                    require(type(value) is int and value >= 0)
                    bucket[k+"_reported"] += value
    require(set(slots) == set(omitted))
    require(sum(c["attempts"] for c in totals.values()) <= d.PHYSICAL-len(omitted))
    return dict(totals)


def score(plan, report):
    require(plan["study"] == d.STUDY and plan["model"] == d.MODEL)
    roster = {x["slot"]: x for x in report["rows"]}
    require(len(roster) == len(report["rows"]))
    panels, omitted, coverage = [], [], Counter()
    for g, h in zip(plan["groups"], report["histories"], strict=True):
        status = d.eligibility(g, h)
        coverage["written"] += int(status["written"])
        coverage["successful_practices"] += status["successes"]
        if not status["eligible"]:
            omitted.extend(r["slot"] for r in g["sequence"])
            panels.append(None)
            continue
        panel = {}
        for r in g["sequence"]:
            row = roster.pop(r["slot"])
            require(row["owner"] == g["owner"] and row["cell"] == r["cell"])
            price, arm, pos = r["cell"]
            flip = d.PRICES[price]
            job = d.scene.task(g, item=dict(width=2, changed=flip))
            panel[price, arm, pos] = _decision(g, job, flip, row["result"])
        panels.append(panel)
    require(not roster)
    return dict(study=d.STUDY, synthetic=plan["synthetic"], coverage=dict(coverage),
                usage=_accounting(report["audit"], d.slots(plan), omitted), **evaluate(panels))
