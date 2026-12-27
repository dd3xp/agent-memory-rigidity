"""Aggregate matched opportunities. No individual text, action vectors or positions."""
from collections import Counter

from .distant49_design import CONDITIONS, STUDY, WIDTHS, jobs
from .distant49_score import summarize, trend


def signs(values):
    return dict(n=len(values), total=sum(values), positive=sum(x > 0 for x in values),
                negative=sum(x < 0 for x in values), tied=values.count(0))


def linear(values):
    result = signs(values)
    n = len(values)
    leave_one = [(sum(values)-v)/(10*(n-1)) for v in values] if n > 1 else []
    return dict(**result, mean_slope=sum(values)/(10*n) if n else None,
                drop_one_mean_range=[min(leave_one), max(leave_one)] if leave_one else None)


def contrast(paths, changed):
    changes = [[p[w, changed]["delta"] for w in WIDTHS] for p in paths]
    complete = [p for p in paths if all(p[w, changed]["joint"] for w in WIDTHS)]
    return dict(net_old=[sum(x) for x in zip(*changes)] if changes else [0]*len(WIDTHS),
                slope=linear([trend(x) for x in changes]),
                adjacent=[signs([x[i+1]-x[i] for x in changes]) for i in range(len(WIDTHS)-1)],
                endpoints=signs([x[-1]-x[0] for x in changes]),
                all_eight_delivered=dict(histories=len(complete),
                    paired_work=[sum(p[w, changed]["cost"] for p in complete) for w in WIDTHS],
                    old_cost=[sum(p[w, changed]["old_cost"] for p in complete) for w in WIDTHS]))


def exposure(items):
    sent = [x for x in items if not x["absent"]]
    ok = [x for x in items if x["delivered"]]
    if any(x["old"] and not x["delivered"] for x in items):
        raise ValueError("Old plan must always deliver")
    return dict(n=len(items), submitted=len(sent), delivered=len(ok), old=sum(x["old"] for x in ok),
                optimal=sum(x["optimal"] for x in ok), charged=sum(x["price"] for x in items),
                rejected_charge=sum(x["price"] for x in sent if not x["delivered"]),
                regret=sum(x["regret"] for x in ok), edits_sent=sum(x["edits"] for x in sent),
                edits_delivered=sum(x["edits"] for x in ok),
                accepted_by_edits=dict(sorted(Counter(str(x["edits"]) for x in ok).items())))


def cell(paths, w, flag):
    pairs = [p[w, flag] for p in paths]
    joint = [p for p in pairs if p["joint"]]
    return dict(width=w, changed=flag, histories=len(paths),
                facts=exposure([p["facts"] for p in pairs]), procedure=exposure([p["procedure"] for p in pairs]),
                old_gap=signs([p["delta"] for p in pairs]),
                delivery_gap=signs([int(p["procedure"]["delivered"])-int(p["facts"]["delivered"]) for p in pairs]),
                paired=signs([p["cost"] for p in joint]), old_cost=sum(p["old_cost"] for p in joint),
                residual_cost=sum(p["cost"]-p["old_cost"] for p in joint))


def aggregate(plan, report):
    scores = summarize(plan, report)
    entries = report["enrollment"]
    owner = {e["owner"]: {} for e in entries if e["admitted"]}
    for pair in scores["pairs"]:
        owner[pair["owner"]][pair["width"], pair["changed"]] = pair
    paths = list(owner.values())
    if any(set(p) != set(CONDITIONS) for p in paths) or len(paths)*16 != len(report["rows"]):
        raise ValueError("Incomplete histories")
    panel = contrast(paths, True)
    if paths and panel["slope"]["mean_slope"] != scores["registered"]["mean_slope"]:
        raise ValueError("Reconstructed contrast does not match primary")
    strict = [owner[e["owner"]] for e in entries if e["admitted"] and e["wins"] == 2]
    splits = []
    for i, layout in enumerate(jobs.LAYOUTS):
        selected = [owner[g["owner"]] for g in plan["schedule"]
                    if g["owner"] in owner and tuple(g["layout"]) == layout]
        splits.append(dict(layout=i+1, repriced=contrast(selected, True), stable=contrast(selected, False)))
    return dict(study=STUDY, widths=list(WIDTHS), primary=scores["registered"],
                enrollment=dict(attempted=len(entries), admitted=len(paths), evaluations=len(report["rows"]),
                                practice_wins=[sum(e["wins"] == i for e in entries) for i in range(3)],
                                no_text=sum(not e["valid"] for e in entries), both_delivered=len(strict)),
                cells=[cell(paths, *key) for key in CONDITIONS], layouts=splits,
                repriced=panel, stable=contrast(paths, False),
                repriced_minus_stable=linear([trend(p[w, True]["delta"]-p[w, False]["delta"] for w in WIDTHS)
                                              for p in paths]),
                both_practice_delivered=dict(repriced=contrast(strict, True), stable=contrast(strict, False)))
