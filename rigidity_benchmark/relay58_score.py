"""Registered choice contrasts and assigned correction outcomes for balanced relays."""

from collections import Counter

from research.build_reuse import canonical
from . import relay58_design as d
from .relay57_score import cell, diff, enrollment, measures, trace, validate
from .schedule_offers import require


def assigned_trace(row, correction):
    """An externally supplied prefix is visible and charged, never a model dispatch."""
    require(row["assigned"] and len(row["routes"]) == 1 and not row["follow"])
    relay, = row["routes"]
    state = d.flip(row["initial"], row["routes"][relay])
    result = trace(row, dict(action="dispatch", relay=relay), correction)
    require(result["events"][0] == ["dispatch", relay, state, 2])
    result["first"] = None
    result["events"][0][0] = "assigned"
    return result


def measure(group, row, outcome):
    if row["assigned"]:
        require(canonical(assigned_trace(row, outcome["finish"])) == canonical(outcome))
    else:
        validate(row, outcome)
    m = measures(group, row, outcome)
    # In an assigned cell "valid" refers only to availability of the prefix.
    if row["assigned"]:
        m.update(missing_dispatch=0, old=0)
    fix = outcome["repair"]
    past = d.repairs(group["practice"][0], group["old"])
    obsolete = bool(row["changed"] and fix == past and not outcome["delivered"])
    m.update(assigned=int(row["assigned"]), expensive=int(m["needed"] == 6),
             exact_old=int(fix == past), old_failure=int(obsolete),
             old_overlap=len(set(fix or "") & set(past)), valid_corrections=int(fix is not None))
    return m


def score_pair(pair):
    require(set(pair) == set(d.ARMS))
    for left, right in (d.ARMS, d.ARMS[::-1]):
        u, v = pair[left], pair[right]
        both = u["delivered"] * v["delivered"]
        cheaper = int(bool(u["old"] and v["valid"] and v["needed"] < u["needed"]))
        u.update(vs_cheaper=cheaper, paid_old=cheaper*both,
                 stale_vs_success=u["stale"]*v["delivered"],
                 stale_both_failed=u["stale"]*(1-v["delivered"]),
                 lower=int(both and u["work"] < v["work"]), only=u["delivered"]-both,
                 joint_work=u["work"]*both, joint_regret=u["regret"]*both)
    for side in pair.values():
        del side["needed"]


def panels(plan, report):
    d.allowed_slots(plan)
    entries = enrollment(plan, report["histories"])
    require(report["study"] == d.STUDY and canonical(report["enrollment"]) == canonical(entries))
    arms = d.assign(plan, report["allocation"])
    views = []
    rows = iter(report["rows"])
    for group, entry in zip(plan["schedule"], entries, strict=True):
        if not entry["admitted"]:
            continue
        panel = {}
        for r in group["sequence"]:
            row = next(rows, {})
            arm = arms[r["slot"]]
            meta = {k: v for k, v in row.items() if k != "outcome"}
            require(canonical(meta) == canonical(dict(**r, owner=group["owner"], arm=arm)))
            panel.setdefault(d.key(r), {})[arm] = measure(group, r, row["outcome"])
        require(set(panel) == set(d.CELLS))
        for pair in panel.values():
            score_pair(pair)
        views.append((group["block"], panel))
    require(len(report["rows"]) == 2*len(d.CELLS)*len(views))
    return entries, views


def signs(values):
    return [sum(x > 0 for x in values), sum(x == 0 for x in values), sum(x < 0 for x in values)]


def contrast(views, changed, axis, metric):
    levels = [d.METHODS, d.BETTER]
    lines = [[(x, y, d.LABELS, changed) if axis == 0 else (y, x, d.LABELS, changed)
              for x in levels[axis]] for y in levels[1-axis]]
    ends = [0, 0]
    fixed = [0, 0]
    blocks, spans = Counter(), []
    for block, panel in views:
        delta = 0
        for i, (low, high) in enumerate(lines):
            left, right = diff(panel[low], metric), diff(panel[high], metric)
            ends[0] += left
            ends[1] += right
            fixed[i] += right-left
            delta += right-left
        blocks[block] += delta
        spans.append(delta)
    require(sum(fixed) == ends[1]-ends[0] == sum(spans) == sum(blocks.values()))
    up = signs(spans)[0]
    return dict(endpoints=ends, fixed=fixed, numerator=sum(fixed), denominator=2*len(views),
                history_signs=signs(spans), block_signs=signs(blocks.values()),
                rising=(len(views) == 4 and up >= 3 and signs(blocks.values())[0] == 2
                        and min(fixed) >= 0 and sum(fixed) > 0 and ends[1] > 0))


def compare(views):
    complete = len(views) == d.WRITERS and all(side["valid"] for _, panel in views
        for key, pair in panel.items() if key[2] == d.LABELS for side in pair.values())
    results = []
    for index, name in enumerate(("methods", "cheaper")):
        def stats(change):
            return {m: contrast(views, change, index, m) for m in ("old", "vs_cheaper", "paid_old")}
        stable, changed = stats(False), stats(True)
        adjusted = changed["old"]["numerator"]-stable["old"]["numerator"]
        gate = complete and adjusted > 0 and changed["old"]["rising"] and changed["vs_cheaper"]["rising"]
        results.append(dict(axis=name, complete=complete, stable=stable, changed=changed,
                            adjusted=adjusted, forward=gate))
    return results


def summarize(plan, report):
    entries, views = panels(plan, report)
    old = [o for h in report["histories"] for o in h["practice"]]
    training = dict(practice=len(old), delivered=sum(o["delivered"] for o in old),
                    notes=sum(e["valid_note"] for e in entries),
                    old_successes=sum(e["old_successes"] for e in entries))
    stats = dict(admissions=len(views), pairs=len(views)*len(d.CELLS), training=training,
                 estimate=len(views) >= 2, stop_counts=True)
    if stats["estimate"]:
        data = [p for _, p in views]
        axes = compare(views)
        stats.update(cells=[cell(data, k) for k in d.CELLS], comparisons=axes,
                     stop_counts=not any(a["forward"] for a in axes))
    return stats
