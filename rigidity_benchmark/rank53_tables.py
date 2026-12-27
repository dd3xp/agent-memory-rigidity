"""Anonymous release accounting for v53, including all assigned opportunities."""

from . import rank53_design as design
from . import rank53_profile as profile
from . import rank53_score as score
from .pick52_score import joint


def joined(data, cells):
    rows = [p[key] for p in data for key in cells]
    both = [r for r in rows if joint(r)]
    out = dict(n=len(rows), joint=len(both), neither=sum(not any(a["delivered"] for a in r.values()) for r in rows))
    for arm, other in (score.ARMS, score.ARMS[::-1]):
        values = {k: sum(r[arm][k] for r in rows) for k in rows[0][arm]}
        paid = sum(r[arm]["delivered_work"] for r in both)
        values.update(
            joint_work=paid if both else None,
            only=sum(r[arm]["delivered"] and not r[other]["delivered"] for r in rows),
            lower=sum(r[arm]["delivered_work"] < r[other]["delivered_work"] for r in both),
            old_vs_miss=sum(r[arm]["old"] and not r[other]["delivered"] for r in rows),
            old_vs_cheaper=sum(r[arm]["old"] and r[arm]["delivered_work"] > r[other]["delivered_work"]
                               for r in both))
        out[arm] = values
    out["joint_ties"] = len(both)-sum(out[a]["lower"] for a in score.ARMS)
    out["joint_gap"] = out["procedure"]["joint_work"]-out["facts"]["joint_work"] if both else None
    return out


def public_counts(plan, report, registered):
    derived = score.summarize(plan, report)
    if derived != registered:
        raise ValueError("Reconstructed registered table differs")
    if registered["admissions"] < 2:
        raise ValueError("Insufficient histories for group disclosure")
    data = score.panels(plan, report)
    by_width, displays = [], []
    for regime in (False, True):
        for w in design.WIDTHS:
            summary = joined(data, [(w, regime, i) for i in (False, True)])
            by_width.append(dict(changed=regime, width=w, **summary))
        for i in (False, True):
            summary = joined(data, [(w, regime, i) for w in score.OPEN])
            displays.append(dict(changed=regime, interior=i, **summary))
    fields = ("admissions", "pairs", "directional", "changed", "stable", "slopes")
    return dict(widths=by_width, displays=displays, profiles=profile.review(plan, report),
                **{k: derived[k] for k in fields})
