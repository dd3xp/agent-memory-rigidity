"""Matched outcomes after two permanent gaps. Use authenticated terminal rows only."""

from collections import Counter

from . import openness47_design as h
from .awm64_design import ARMS
from .awm64_interrupted import schedule
from .awm64_ledger import check
from .awm64_periods import _pair_stats
from .awm64_transitions import category, distribution, signature
from .awm64_windows import support
from .openness47_score import sign_check, verify


def _summary(cells, arm):
    pairs, four = [], []
    tags = Counter()
    by_width = {}
    values, changes = [], []
    for width in h.WIDTHS:
        for changed in (False, True):
            available = [c[width, changed] for c in cells
                         if {"facts", arm} <= set(c[width, changed])]
            item = dict(assigned=len(cells), available=len(available),
                        contrast=_pair_stats(available, arm))
            by_width[f"{width}-{'changed' if changed else 'stable'}"] = item
    for panel in cells:
        delta = {}
        for w in h.WIDTHS[1:]:
            stable, changed = panel[w, False], panel[w, True]
            both = ("facts", arm)
            if any(k not in changed for k in both):
                continue
            pairs.append(changed)
            delta[w] = int(changed[arm]["old"]) - int(changed["facts"]["old"])
            if any(k not in stable for k in both):
                continue
            categories = [tuple(p[k]["category"] for k in both) for p in (stable, changed)]
            periods = {p[k]["period"] for p in (stable, changed) for k in both}
            label = str(next(iter(periods))) if len(periods) == 1 else "cross"
            tags[label] += 1
            four.append((label, signature(*categories)))
        if len(delta) == 3:
            values.append(sum(delta.values()))
        if 2 in delta and 16 in delta:
            changes.append(delta[16]-delta[2])

    def stratum(pair):
        x, y = pair["facts"]["period"], pair[arm]["period"]
        return str(x) if x == y else "cross"

    by_period = {}
    for key in ("1", "2", "3", "cross"):
        subset = [p for p in pairs if stratum(p) == key]
        by_period[key] = dict(n=len(subset), contrast=_pair_stats(subset, arm),
                              transitions=distribution([s for label, s in four if label == key]))
    check(sum(r["n"] for r in by_period.values()) == len(pairs)
          and sum(tags.values()) == len(four), "Period coverage changed")
    sign = sign_check(changes)
    return dict(writers=len(cells), assigned=3*len(cells), pairs=len(pairs),
                complete_primary=bool(cells) and len(pairs) == 3*len(cells),
                contrast=_pair_stats(pairs, arm), transitions=distribution([s for _, s in four]),
                by_period=by_period, by_width=by_width,
                available_writer_directions=dict(n=len(values), plus=sum(d > 0 for d in values),
                                                 minus=sum(d < 0 for d in values), tied=values.count(0)),
                exploratory_wide_minus_two={k: v for k, v in sign.items()
                                            if k not in ("positive_support", "reverse_support")})


def window_effects(groups, histories, windows):
    """A missing pair never drops the other arms or manufactures a zero-valued bill."""
    status = support(groups, windows, [])
    check(status["period_counts"] == [7, 2, 1013] and status["bounds"]["unknown"] == 2,
          "Requires the fixed three-window design")
    periods = {row["slot"]: (i, row["result"])
               for i, (rows, _) in enumerate(windows, 1) for row in rows}
    expected = [item["slot"] for _, item in schedule(groups)]
    check([gap for _, gap in windows] == [expected[7], expected[10], None], "Wrong omissions")
    strata = {"assigned": [], "joint_memory": [], "v47_eligible": []}
    available = Counter()
    wins = Counter()
    for g, history in zip(groups, histories, strict=True):
        check(g["owner"] == history["owner"] and len(history["old"]) == 2, "Wrong history")
        won = sum(verify(x, h.task(g, old=i))["delivered"] for i, x in enumerate(history["old"]))
        wins[str(won)] += 1
        notes = history["notes"]
        for arm in ARMS[1:]:
            available[arm] += notes[arm] is not None
        panel = {(w, flag): {} for w in h.WIDTHS for flag in (False, True)}
        for item in g["sequence"]:
            if item["slot"] not in periods:
                continue
            period, action = periods[item["slot"]]
            w, flag = item["width"], item["changed"]
            result = verify(action, h.task(g, item=item))
            result.update(period=period, old=action["plan"] == h.display(h.A, g["names"]))
            if w > 1:
                result["category"] = category(g, w, flag, action)
            panel[w, flag][item["arm"]] = result
        strata["assigned"].append(panel)
        if all(notes[a] for a in ARMS[1:]):
            strata["joint_memory"].append(panel)
        if won and notes["procedure"]:
            strata["v47_eligible"].append(panel)
    summaries = {name: {arm: _summary(cells, arm) for arm in ARMS[1:]} for name, cells in strata.items()}
    for arm, row in summaries["assigned"].items():
        bounds = status["bounds"]["versus_facts"][arm]
        census = status["methods"][arm]
        obs = row["contrast"]
        check(row["pairs"] == census["changed"]["observed"] == bounds["complete_pairs"]
              and row["transitions"]["total"] == census["stable_and_changed"]["observed"]
              and obs["to_old"] == bounds["available_to_old"]
              and obs["from_old"] == bounds["available_from_old"], "Different observed data")
        for key, part in row["by_period"].items():
            def count(unit):
                return unit["cross_period"] if key == "cross" else unit["within_period"].get(int(key), 0)
            check(part["n"] == count(census["changed"]) and
                  part["transitions"]["total"] == count(census["stable_and_changed"]), "Window mismatch")
        check((obs["to_old"]-obs["from_old"] if row["complete_primary"] else None)
              == bounds["registered_net"], "Invalid promotion of incomplete primary outcome")
    return dict(support=status, scopes=summaries, histories_by_practice_wins=dict(wins),
                artifact_counts=dict(available), complete_panel=False)
