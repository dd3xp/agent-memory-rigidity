"""Exact within-job workflow exchanges, independent of live model transport."""
from collections import Counter
from math import comb

from research.build_reuse import canonical
from . import crossed48_design as d
from .openness47_score import verify
from .price44_request import valid_note


def admissions(plan, histories):
    if len(histories) != d.WRITERS:
        raise ValueError("Incomplete acquisition")
    enrolled = []
    for i, g in enumerate(plan["schedule"]):
        pair = histories[2*i:2*i+2]
        wins, valid = [], []
        for j, h in enumerate(pair):
            if h["owner"] != 2*i+j+1 or len(h["old"]) != 2:
                raise ValueError("Mismatched writer")
            wins.append(sum(verify(a, d.wide.task(g, old=k))["delivered"] for k, a in enumerate(h["old"])))
            valid.append(h["note"] is not None and valid_note(dict(workflow=h["note"])))
        same = canonical(pair[0]["old"]) == canonical(pair[1]["old"])
        admitted = wins == [2, 2] and same and all(valid)
        enrolled.append(dict(owner=i+1, wins=wins, valid=valid, matched_history=same,
                             admitted=admitted, sham=admitted and pair[0]["note"] == pair[1]["note"]))
    return enrolled


def rounds(plan, enrolled):
    for i in range(0, 40, 5):
        yield [(g, g["sequence"][i:i+5]) for g, e in zip(plan["schedule"], enrolled, strict=True)
               if e["admitted"]]


def differences(m):
    """Multiplicity among six balanced placements when m decisions chose the old solution."""
    if type(m) is not int or not 0 <= m <= 4:
        raise ValueError("Bad count")
    return {2*k-m: comb(m, k)*comb(4-m, 2-k) for k in range(max(0, m-2), min(m, 2)+1)}


def contrasts(k):
    if len(k) != 4 or any(type(i) is not int or i not in (0, 1, 2) for i in k):
        raise ValueError("Expected four duplicate-cell counts")
    a, b, c, e = k
    noise = sum(i*(2-i) for i in k)
    return dict(product=(a-c)*(b-e), disagreements=noise, totals=[a+c, b+e],
                note_squared=((a+b-c-e)**2-noise)/16,
                task_squared=((a+c-b-e)**2-noise)/16)


def exact(cells):
    if not cells:
        return None
    mass = {0: 1}
    observed = 0
    for item in cells:
        observed += item["product"]
        m, n = item["totals"]
        terms = Counter()
        for dx, mx in differences(m).items():
            for dy, my in differences(n).items():
                terms[dx*dy] += mx*my
        if sum(terms.values()) != 36 or item["product"] not in terms:
            raise ValueError("Invalid randomization support")
        out = Counter()
        for key, count in mass.items():
            for value, mult in terms.items():
                out[key+value] += count*mult
        mass = out
    tail = sum(count for key, count in mass.items() if key >= observed)
    total = 36**len(cells)
    if sum(mass.values()) != total:
        raise ValueError("Lost allocations")
    return dict(pairs=len(cells), statistic=observed, numerator=tail, denominator=total,
                p=tail/total, signal=observed > 0 and 20*tail <= total)


def summarize(plan, report):
    d.allowed_slots(plan)
    enrolled = admissions(plan, report["histories"])
    if report["study"] != d.STUDY or canonical(enrolled) != canonical(report["enrollment"]):
        raise ValueError("Enrollment changed")
    arms = d.assign(plan, report["allocation"])
    rows = report["rows"]
    if len(rows) != 40*sum(e["admitted"] for e in enrolled):
        raise ValueError("Incomplete decisions")
    by_task = {}
    groups = []
    at = 0
    for turn in rounds(plan, enrolled):
        for g, slots in turn:
            old = d.wide.display(d.wide.A, g["names"])
            result = {"left": [], "right": [], "facts": []}
            for x in slots:
                row = rows[at]
                at += 1
                arm = arms[x["slot"]]
                if canonical(row) != canonical(dict(**x, owner=g["owner"], arm=arm, outcome=row["outcome"])):
                    raise ValueError("Wrong task or exposure")
                stats = verify(row["outcome"], d.job(g, x))
                result[arm].append(dict(stats, old=row["outcome"]["plan"] == old))
            key = g["owner"], x["width"], x["changed"], x["twin"]
            by_task[key] = result
    for e in enrolled:
        if e["admitted"]:
            for width in d.WIDTHS:
                for changed in (False, True):
                    tasks = [by_task[e["owner"], width, changed, t] for t in (0, 1)]
                    k = [sum(y["old"] for y in task[a]) for a in ("left", "right") for task in tasks]
                    groups.append(dict(owner=e["owner"], width=width, changed=changed,
                                       sham=e["sham"], jobs=tasks, **contrasts(k)))
    eligible = [r for r in groups if r["changed"] and not r["sham"]]
    return dict(registered=exact(eligible), groups=groups, enrollment=enrolled)
