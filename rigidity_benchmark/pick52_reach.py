"""Identify submissions that require the larger solution set, without requerying an agent."""
from collections import Counter
from itertools import product

from . import pick52_design as d
from . import pick52_score as score


def band(g, r):
    """Earliest tolerance that accepts this choice. None covers absent or never feasible."""
    a = r["outcome"]
    if a["choices"] is None:
        return None
    job = d.job(g, r)
    error = sum(next(v for label, v, _ in job["options"][group] if label == a["choices"][group])
                for group in d.GROUPS)
    return next((w for w, limit in zip(d.WIDTHS, g["limits"], strict=True) if abs(error) <= limit), None)


def tally(plan, report):
    """Summarize added options and their intersection with optimal and remote choices."""
    panels = score.panels(plan, report)
    if not panels:
        return []
    groups = {g["owner"]: g for g in plan["schedule"]}
    admitted = [h["owner"] for h in report["enrollment"] if h["admitted"]]
    accepted = dict(zip(admitted, panels, strict=True))
    totals = {(w, c, m, a): Counter() for w in score.WIDE for c, m, a in
              product((False, True), (False, True), score.ARMS)}
    for row in report["rows"]:
        w, c, m, arm, h = (row[k] for k in ("width", "changed", "many", "arm", "owner"))
        if w not in score.WIDE:
            continue
        earliest = band(groups[h], row)
        value = accepted[h][w, c, m][arm]
        if bool(value["delivered"]) != (earliest is not None and earliest <= w):
            raise ValueError("First feasible width disagrees with delivery")
        added = int(value["delivered"] and earliest > score.OPEN[0])
        if added > value["remote"] or added and value["optimal"] and not (c and m):
            raise ValueError("Inconsistent expansion")
        totals[w, c, m, arm].update(
            n=1, delivered=value["delivered"], remote=value["remote"], remote_optimal=value["remote_optimal"],
            first_ten_remote=value["remote"]-added, above_ten=added, added_here=int(earliest == w),
            optimal_above_ten=added*value["optimal"])
    if any(t["n"] != len(panels) for t in totals.values()):
        raise ValueError("Wrong opportunity denominator")
    return [dict(width=w, changed=c, many=m, arm=a, **totals[w, c, m, a]) for w, c, m, a in totals]
