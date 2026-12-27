"""Descriptive continuation only. Never fill the original registered test."""
from research.build_reuse import canonical
from .distant49_aggregate import cell, contrast, linear
from .distant49_design import CONDITIONS, WIDTHS, assign, job, jobs
from .distant49_score import admissions, anchor, rounds, trend, verify
from .distant49b_design import INTERRUPTED, OFFSET, STUDY, restricted


def missing_bounds(slope):
    """Finite-sample sensitivity, assuming nothing about the two missing histories."""
    n = slope["n"]
    if not n:
        return None
    s = slope["total"]
    margin = slope["positive"] - slope["negative"]
    scenarios = [dict(extra=k, low=(s-8*k)/(10*(n+k)), high=(s+8*k)/(10*(n+k)),
                      signs=[margin-k, margin+k]) for k in range(INTERRUPTED+1)]
    return dict(scenarios=scenarios, low=min(r["low"] for r in scenarios),
                high=max(r["high"] for r in scenarios),
                sign_margin=[margin-INTERRUPTED, margin+INTERRUPTED])


def summarize(plan, report):
    plan = restricted(plan)
    entries = admissions(plan, report["histories"])
    arms = assign(plan, report["allocation"])
    if report["study"] != STUDY or canonical(entries) != canonical(report["enrollment"]):
        raise ValueError("Unexpected enrollment")
    stream = iter(report["rows"])
    comparisons = {e["owner"]: {} for e in entries if e["admitted"]}
    for turn in rounds(plan, entries):
        for g, pair in turn:
            spec, old = job(g, pair[0]), anchor(g)
            outcomes = {}
            for x in pair:
                row = next(stream, {})
                arm = arms[x["slot"]]
                expected = dict(**x, owner=g["owner"], arm=arm)
                if canonical({k: v for k, v in row.items() if k != "outcome"}) != canonical(expected):
                    raise ValueError("Unmatched decision")
                outcomes[arm] = verify(row["outcome"], spec, old)
            a, f = outcomes["procedure"], outcomes["facts"]
            delta, both = int(a["old"])-int(f["old"]), a["delivered"] and f["delivered"]
            cell = (pair[0]["width"], pair[0]["changed"])
            comparisons[g["owner"]][cell] = dict(**outcomes, delta=delta, joint=both,
                cost=a["price"]-f["price"] if both else None,
                old_cost=(12*delta if cell[1] else 0) if both else None)
    if next(stream, None) is not None or any(set(c) != set(CONDITIONS) for c in comparisons.values()):
        raise ValueError("Unexpected decision coverage")
    return dict(registered=None, pairs=[
        dict(owner=owner, width=w, changed=flag, **cells[w, flag])
        for owner, cells in comparisons.items() for w, flag in CONDITIONS])


def aggregate(plan, report):
    scores = summarize(plan, report)
    entries = report["enrollment"]
    owner = {e["owner"]: {} for e in entries if e["admitted"]}
    for pair in scores["pairs"]:
        owner[pair["owner"]][pair["width"], pair["changed"]] = pair
    paths = list(owner.values())
    if any(set(p) != set(CONDITIONS) for p in paths) or len(paths)*16 != len(report["rows"]):
        raise ValueError("Incomplete histories")
    panel, stable = contrast(paths, True), contrast(paths, False)
    strict = [owner[e["owner"]] for e in entries if e["admitted"] and e["wins"] == 2]
    fresh = [row for n, row in owner.items() if n > OFFSET]
    splits = []
    for i, layout in enumerate(jobs.LAYOUTS):
        selected = [owner[g["owner"]] for g in plan["schedule"]
                    if g["owner"] in owner and tuple(g["layout"]) == layout]
        splits.append(dict(layout=i+1, repriced=contrast(selected, True), stable=contrast(selected, False)))
    return dict(study=STUDY, widths=list(WIDTHS), primary=None, descriptive_only=True,
                enrollment=dict(completed=len(entries), interrupted=INTERRUPTED, admitted=len(paths),
                                evaluations=len(report["rows"]), fresh_admitted=len(fresh),
                                practice_wins=[sum(e["wins"] == i for e in entries) for i in range(3)],
                                no_text=sum(not e["valid"] for e in entries), both_delivered=len(strict)),
                cells=[cell(paths, *key) for key in CONDITIONS], layouts=splits,
                repriced=panel, stable=stable,
                missing=dict(repriced=missing_bounds(panel["slope"]), stable=missing_bounds(stable["slope"])),
                repriced_minus_stable=linear([trend(p[w, True]["delta"]-p[w, False]["delta"] for w in WIDTHS)
                                              for p in paths]),
                untouched=dict(repriced=contrast(fresh, True), stable=contrast(fresh, False)),
                both_practice_delivered=dict(repriced=contrast(strict, True), stable=contrast(strict, False)))
