"""Matched v64 contrasts when one stable answer is unknown.

Input rows must already be authenticated. No trial, repair, outcome filling,
or inference about the unobserved reply is performed here.
"""

from collections import Counter

from . import openness47_design as h
from .awm64_design import ARMS
from .awm64_interrupted import schedule
from .awm64_ledger import check
from .awm64_missing import panel_bounds
from .awm64_score import paired
from .awm64_transitions import category, distribution, signature
from .openness47_score import sign_check, verify


def _pair_stats(pairs, arm):
    if not pairs:
        return None
    totals = {}
    for key in ("facts", arm):
        rows = [p[key] for p in pairs]
        totals[key] = dict(
            old=sum(x["old"] for x in rows), delivered=sum(x["delivered"] for x in rows),
            optimal=sum(x["optimal"] for x in rows), absent=sum(x["absent"] for x in rows),
            failed_bill=sum(x["price"] for x in rows if not x["delivered"]),
            joint_bill=sum(p[key]["price"] for p in pairs if p[arm]["delivered"] and p["facts"]["delivered"]),
        )
    delta = paired(arm, pairs)
    check(totals[arm]["joint_bill"] - totals["facts"]["joint_bill"] == delta["excess"],
          "Joint bill mismatch")
    return dict(delta, totals=totals)


def _period(tags):
    return next(iter(tags)) if len(tags) == 1 else "cross_period"


def _parts(parts):
    return {key: len(parts[key]) for key in ("original", "later", "cross_period")}


def _cell(writers, arm, width, changed):
    pairs = []
    periods = {k: [] for k in ("original", "later", "cross_period")}
    for cells in writers:
        block = cells[width, changed]
        if "facts" in block and arm in block:
            periods[_period({block[key]["period"] for key in ("facts", arm)})].append(block)
            pairs.append(block)
    return dict(assigned=len(writers), available=len(pairs), missing=len(writers)-len(pairs),
                by_period=_parts(periods), observed=_pair_stats(pairs, arm))


def _multi(writers, arm):
    widths = h.WIDTHS[1:]
    pairs, changes, directions = [], [], []
    periods = {k: [] for k in ("original", "later", "cross_period")}
    for cells in writers:
        deltas = {}
        for w in widths:
            s, c = cells[w, False], cells[w, True]
            if arm not in c or "facts" not in c:
                continue
            pairs.append(c)
            deltas[w] = int(c[arm]["old"]) - int(c["facts"]["old"])
            if arm in s and "facts" in s:
                tags = {part[x]["period"] for part in (s, c) for x in ("facts", arm)}
                choices = [tuple(part[x]["category"] for x in ("facts", arm)) for part in (s, c)]
                periods[_period(tags)].append(signature(*choices))
        if len(deltas) == len(widths):
            directions.append(sum(deltas.values()))
            changes.append(deltas[16] - deltas[2])
    expected = len(widths) * len(writers)
    complete = bool(writers) and len(pairs) == expected
    paired_data = _pair_stats(pairs, arm)
    quartets = [tag for group in periods.values() for tag in group]
    out = dict(
        assigned=expected, available=len(pairs), observed=paired_data, complete_primary=complete,
        net=None, net_by_writer=None, wide_minus_two=None,
        stable_changed=dict(missing=expected-len(quartets), matched=distribution(quartets),
                            by_period=_parts(periods), later_only=distribution(periods["later"])),
    )
    if complete:
        check(len(directions) == len(writers) and
              sum(directions) == paired_data["to_old"] - paired_data["from_old"], "Primary mismatch")
        counts = Counter((n > 0) - (n < 0) for n in directions)
        sign = sign_check(changes)
        out.update(net=sum(directions), net_by_writer=dict(plus=counts[1], minus=counts[-1], tie=counts[0]),
                   wide_minus_two={k: v for k, v in sign.items()
                                   if k not in ("positive_support", "reverse_support")})
    return out


def _compare(writers, arm):
    cells = {f"{w}-{label}": _cell(writers, arm, w, flag)
             for w in h.WIDTHS for flag, label in ((False, "stable"), (True, "changed"))}
    return dict(cells=cells, changed_multi=_multi(writers, arm))


def _scopes(groups, histories, by_slot, earlier):
    scopes = {"assigned": [], "joint_memory": [], "v47_eligible": []}
    for group, history in zip(groups, histories, strict=True):
        check(history["owner"] == group["owner"] and len(history["old"]) == 2, "History binding")
        old = h.display(h.A, group["names"])
        acquired = sum(verify(action, h.task(group, old=i))["delivered"]
                       for i, action in enumerate(history["old"]))
        cells = {(w, c): {} for w in h.WIDTHS for c in (False, True)}
        for item in group["sequence"]:
            slot = item["slot"]
            if slot not in by_slot:
                continue
            action = by_slot[slot]
            w, flag = item["width"], item["changed"]
            score = verify(action, h.task(group, item=item))
            score.update(old=action["plan"] == old, period="original" if slot in earlier else "later")
            if w > 1:
                score["category"] = category(group, w, flag, action)
            cells[w, flag][item["arm"]] = score
        scopes["assigned"].append(cells)
        if acquired and history["notes"]["procedure"]:
            scopes["v47_eligible"].append(cells)
        if all(history["notes"][arm] for arm in ARMS[1:]):
            scopes["joint_memory"].append(cells)
    return {name: dict(writers=len(values), versus_facts={a: _compare(values, a) for a in ARMS[1:]})
            for name, values in scopes.items()}


def period_summary(groups, histories, original, later, *, unknown, unopened):
    """Preserve support on each arm independently, including incomplete factual pairs."""
    roster = [item for _, item in schedule(groups)]
    slots = [r["slot"] for r in roster]
    earlier = [r["slot"] for r in original]
    extension = [r["slot"] for r in later]
    check(len(earlier) == 7 and len(unknown) == 1 and
          earlier + list(unknown) + extension + list(unopened) == slots and
          roster[7]["changed"] is False and roster[7]["width"] > 1, "Period boundary")
    rows = list(original) + list(later)
    bounds = panel_bounds(groups, rows, unknown=unknown, unopened=unopened)
    by_slot = {r["slot"]: r["result"] for r in rows}
    scopes = _scopes(groups, histories, by_slot, set(earlier))
    for arm, check_row in bounds["versus_facts"].items():
        result = scopes["assigned"]["versus_facts"][arm]["changed_multi"]
        data = result["observed"] or {}
        matched = sum(c["stable_changed_quartets"] for c in check_row["coverage"].values())
        check(result["available"] == check_row["complete_pairs"] and
              result["stable_changed"]["matched"]["total"] == matched and
              result["net"] == check_row["registered_net"] and
              data.get("to_old", 0) == check_row["available_to_old"] and
              data.get("from_old", 0) == check_row["available_from_old"], "Bounds disagree")
    return dict(periods=dict(original=len(original), later=len(later)), bounds=bounds, scopes=scopes,
                complete_panel=False)
