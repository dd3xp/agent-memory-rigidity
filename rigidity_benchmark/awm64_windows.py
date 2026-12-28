"""Support of the v64 contrasts across verified experimental periods.

An interruption consumes its position permanently. Future coverage is a
structural ceiling, with no artificial answers or assumptions about costs.
"""

from collections import Counter

from .awm64_design import ARMS
from .awm64_interrupted import schedule
from .awm64_ledger import check
from .awm64_missing import panel_bounds
from .openness47_design import WIDTHS


def _support(blocks, periods, unknown):
    same = Counter()
    mixed = observed = lost = 0
    for block in blocks:
        if unknown.intersection(block):
            lost += 1
        elif all(slot in periods for slot in block):
            observed += 1
            labels = {periods[slot] for slot in block}
            if len(labels) == 1:
                same[labels.pop()] += 1
            else:
                mixed += 1
    return dict(assigned=len(blocks), observed=observed, permanently_missing=lost,
                ceiling=len(blocks) - lost, within_period=dict(sorted(same.items())),
                cross_period=mixed)


def support(groups, windows, unopened):
    """Each window contains verified answer rows and its optional trailing gap.

    Only the last window can close without a gap. Validate chronology against
    the original randomized schedule, never the numerical order of slot IDs.
    """
    check(bool(windows), "Missing periods")
    ordered = [item["slot"] for _, item in schedule(groups)]
    rows, unknown, order, periods = [], [], [], {}
    for i, (answers, gap) in enumerate(windows, 1):
        check(gap is not None or (i == len(windows) and answers), "Unexplained boundary")
        for row in answers:
            rows.append(row)
            order.append(row["slot"])
            periods[row["slot"]] = i
        if gap is not None:
            unknown.append(gap)
            order.append(gap)
    check(order + list(unopened) == ordered, "Altered chronological partition")
    bounds = panel_bounds(groups, rows, unknown=unknown, unopened=unopened)
    blocked = set(unknown)
    index = {(g["owner"], item["width"], item["changed"], item["arm"]): item["slot"]
             for g, item in schedule(groups)}
    methods = {}
    for arm in ARMS[1:]:
        pairs, quartets = [], []
        for g in groups:
            for width in WIDTHS[1:]:
                quartet = [index[g["owner"], width, flag, key] for flag in (True, False)
                           for key in ("facts", arm)]
                pairs.append(quartet[:2])
                quartets.append(quartet)
        p = _support(pairs, periods, blocked)
        q = _support(quartets, periods, blocked)
        contrast = bounds["versus_facts"][arm]
        check(p["observed"] == contrast["complete_pairs"] and
              q["observed"] == sum(c["stable_changed_quartets"] for c in contrast["coverage"].values()),
              "Contrast support mismatch")
        methods[arm] = dict(changed=p, stable_and_changed=q)
    return dict(period_counts=[len(answers) for answers, _ in windows], bounds=bounds, methods=methods)
