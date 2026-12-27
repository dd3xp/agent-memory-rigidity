"""Record all successful work thresholds on the same fixed set of initial opportunities."""
from collections import Counter
from itertools import product

from . import amount51_design as d
from .amount51_score import ARMS, panels, summarize
from .distant49_score import anchor, encode


CAPS = tuple(range(62, 75, 2))
CORE = (62, 64, 72, 74)


def geometry(plan):
    """Only the middle three prices can correspond to an additional solution."""
    for g in plan["schedule"]:
        for changed in (False, True):
            costs = {}
            for x in g["sequence"]:
                if x["changed"] == changed and not x["aid"]:
                    costs[x["width"]] = {encode(p): c for p, c in d.jobs.options(d.job(g, x)).items()}
            core = costs[4]
            if sorted(core.values()) != list(CORE) or core[anchor(g)] != (74 if changed else 62):
                raise ValueError("Anchor prices do not match")
            for width in d.WIDTHS:
                add = (width-4)//4
                expected = Counter(CORE) + Counter({66: add, 68: 2*add, 70: add})
                if not core.items() <= costs[width].items() or Counter(costs[width].values()) != expected:
                    raise ValueError("Unexpected solution geometry")


def tabulate(pairs):
    """Count the two discordant directions and both successes at every ceiling."""
    if not pairs:
        raise ValueError("No matched opportunities")
    for p in pairs:
        if any(p[k]["delivered"] and p[k]["price"] not in CAPS for k in ARMS):
            raise ValueError("Unexpected paid price")
    out = []
    for cap in CAPS:
        outcomes = Counter(tuple(p[k]["delivered"] and p[k]["price"] <= cap for k in ARMS)
                           for p in pairs)
        out.append(dict(cap=cap, both=outcomes[True, True], procedure_only=outcomes[True, False],
                        facts_only=outcomes[False, True], neither=outcomes[False, False]))
    return out


def curves(plan, report, scores):
    if not scores["estimate"] or summarize(plan, report) != scores:
        raise ValueError("Requires a verified complete panel")
    geometry(plan)
    data = panels(plan, report)
    result = []
    for changed, aid in product((False, True), repeat=2):
        pairs = [p[w, changed, aid] for p in data for w in d.WIDTHS]
        curve = tabulate(pairs)
        cells = [x for x in scores["cells"] if x["changed"] == changed and x["aid"] == aid]
        for arm in ARMS:
            cumulative = [r["both"]+r[arm+"_only"] for r in curve]
            freq = dict(zip(CAPS, [b-a for a, b in zip([0]+cumulative[:-1], cumulative, strict=True)], strict=True))
            if (cumulative[-1] != sum(x[arm]["delivered"] for x in cells)
                    or freq[62] != sum(x[arm]["optimal"] for x in cells)
                    or freq[74 if changed else 62] != sum(x[arm]["old"] for x in cells)
                    or sum(freq[k] for k in (66, 68, 70)) != sum(x[arm]["delivered_added"] for x in cells)
                    or sum(k*v for k, v in freq.items()) != sum(x[arm]["delivered_work"] for x in cells)):
                raise ValueError("Thresholds do not reproduce independent price accounting")
        result.append(dict(changed=changed, aid=aid, n=len(pairs), counts=curve))
    return result
