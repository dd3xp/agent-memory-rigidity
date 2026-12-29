"""v64 offline sensitivity. Use only anonymous counts and the public design.

Filter to the three repriced multi-solution conditions before applying a rule.
No data here links any trial schedule to any particular writer's outcome.
"""
from collections import Counter
from fractions import Fraction
from itertools import product
import json
from pathlib import Path
from typing import NamedTuple

from research.paper.forced_accounts import SOURCE, accounts, require, sum_accounts
from research.paper.selective_memory import CHANGED_MULTI, F, P, PENALTY
from research.paper.shared_history import cost_changes
from rigidity_benchmark.awm64_design import replica
from rigidity_benchmark.awm64_public import TYPES
from rigidity_benchmark.awm64_width_overlap import BITS, compatible, describe

LOW, MID, HIGH = BITS  # widths 2, 8, 16
DESIGN = dict(zip((2, 8, 16), BITS, strict=True))


def schedule_counts():
    # _main in awm64_design retains the v47 job order, then shuffles arms.
    orders = Counter(tuple(DESIGN[j["width"]] for j in g["sequence"][::2]
                           if j["changed"] and j["width"] in DESIGN)
                     for g in replica()["schedule"])
    require(orders.total() == 32 and all(sorted(o) == sorted(BITS) for o in orders))
    return orders


def warning_counts(branch):
    """When both AWM arms have zero old choices, split types count self alone."""
    panel = branch["scientific"]["assigned"]["cells"]
    for key in CHANGED_MULTI:
        totals = panel[key]["totals"]
        require(all(totals[a]["old"] == 0 for a in ("awm_rule", "awm_lm")))
        p = totals[P]
        require(p["delivered"] == p["optimal"] + p["old"] == 32)
        require(p["price"] == 22 * p["optimal"] + 34 * p["old"])
    counts = [0] * 4
    for shape, n in zip(TYPES, branch["split_histogram"], strict=True):
        require(type(n) is int and n >= 0 and (n == 0 or max(shape) <= 1))
        if n:
            counts[sum(shape)] += n
    require(sum(counts) == 32)
    require(sum(i * n for i, n in enumerate(counts)) ==
            sum(panel[k]["totals"][P]["old"] for k in CHANGED_MULTI))
    return counts


def layouts(raw):
    """Possible joint frequencies of harmful and observable bit masks."""
    branch = raw["models"]["gemini-3.5-flash-lite"]
    overlap = describe(raw)
    require(overlap == json.loads((SOURCE / "width-overlap.json").read_bytes()))
    panel = branch["scientific"]["assigned"]
    margins = overlap["old_against_best"]["counts"]
    totals = [panel["cells"][s]["totals"] for s in CHANGED_MULTI]
    require([t[F]["old"] for t in totals] == [1, 0, 0])
    require([t[P]["old"] - h for t, h in zip(totals, margins, strict=True)] == [1, 0, 0])
    net = branch["net_histograms"][P][3:]
    wide = panel["wide_minus_two"][P]["counts"][1:4]
    tables = compatible(margins, net, wide)
    warnings = warning_counts(branch)
    candidates = []
    for table in tables:
        # The one shared expensive delivery adds a LOW warning to one non-LOW
        # class. Keep only placements with the observed warning multiplicities.
        for mask, n in enumerate(table):
            if n == 0 or mask & LOW:
                continue
            freq = Counter({(i, i): t for i, t in enumerate(table) if t})
            freq[mask, mask] -= 1
            freq[mask, mask | LOW] += 1
            sizes = [sum(t for (_, w), t in freq.items() if w.bit_count() == j)
                     for j in range(4)]
            if sizes == warnings:
                candidates.append(+freq)
    require(candidates and sum(margins) == 17)
    return net, warnings, candidates


class Count(NamedTuple):
    after_first: int = 0
    after_second: int = 0
    helped_histories: int = 0
    avoided: int = 0
    low_residual: int = 0
    mid_residual: int = 0
    harmful_second: int = 0
    harmful_last: int = 0

    def plus(self, other):
        return Count(*(a + b for a, b in zip(self, other, strict=True)))


def contribution(harm, warning, order, mode):
    """Pay for the triggering job. Suppress self only on its strict suffix."""
    if mode == "paired_two":
        flag = harm & LOW
    elif mode == "bill_two":
        flag = warning & LOW
    else:
        require(mode == "first_bill")
        flag = warning
    first, second, last = order
    cut1 = int(bool(first & flag))
    cut2 = int(not cut1 and bool(second & flag))
    tail = (second | last) if cut1 else (last if cut2 else 0)
    hits = tail & harm
    residual = tail & ~warning
    return Count(cut1, cut2, int(bool(hits)), hits.bit_count(),
                 int(bool(residual & LOW)), int(bool(residual & MID)),
                 int(bool(harm & second)), int(bool(harm & last)))


def possible_counts(layout, orders, mode):
    """Dynamic program over table margins, not a reconstruction of assignments.

    Unflagged classes contribute zero and can fill any leftover schedule cells.
    """
    require(orders.total() == layout.total() == 32)
    require(all(h & w == h for h, w in layout))
    start = tuple(orders.values())
    states = {(start, Count())}
    for (harm, warning), amount in layout.most_common():
        if not warning:
            continue
        moves = [contribution(harm, warning, o, mode) for o in orders]
        for _ in range(amount):
            new = set()
            for left, total in states:
                for i, move in enumerate(moves):
                    if left[i]:
                        after = left[:i] + (left[i] - 1,) + left[i + 1:]
                        new.add((after, total.plus(move)))
            states = new
    return {t for _, t in states}


def adverse(costs):
    """For non-warning withdrawals the only nonzero charges are these three."""
    require(PENALTY == 20)
    require(costs == [Counter({12: 5, 0: 26, -22: 1}),
                      Counter({12: 6, 0: 24, -2: 1, -24: 1}),
                      Counter({12: 6, 0: 26})])
    # Each tuple gives (width bit, added fee, lost deliveries) on using facts.
    return ((LOW, 2, 1), (MID, 2, 0), (MID, 4, 1))


def adjustments(t, events):
    # Non-warning cells have size 26 per width. At most eight are selected,
    # so every unused adverse entry fits in the unselected complement.
    require(0 <= t.low_residual <= 8 and 0 <= t.mid_residual <= 8)
    for subset in product((0, 1), repeat=len(events)):
        chosen = [e for e, take in zip(events, subset, strict=True) if take]
        n = Counter(x[0] for x in chosen)
        if n[LOW] <= t.low_residual and n[MID] <= t.mid_residual:
            yield sum(x[1] for x in chosen), sum(x[2] for x in chosen)


def interval(values):
    seq = list(values)
    return [min(seq), max(seq)]


def evaluate(counts, events, ledger):
    """All 96 slots are billed, including triggers, refusals and missed alarms."""
    def bounds(fn):
        return interval(fn(t) for t in counts)

    def random_hits(t):
        # Shuffle the multiset of withdrawal suffixes among the 32 histories.
        return Fraction(t.after_first * t.harmful_second +
                        (t.after_first + t.after_second) * t.harmful_last, 32)

    effects = {(12 * t.avoided - fee, lost)
               for t in counts for fee, lost in adjustments(t, events)}
    paid = ledger[P].paid
    extra = paid - ledger[F].paid - PENALTY * ledger[F].missed
    saved = interval(s - lost * PENALTY for s, lost in effects)
    return dict(
        histories_with_withdrawals=bounds(lambda t: t.after_first + t.after_second),
        histories_with_hits=bounds(lambda t: t.helped_histories),
        histories_without_hits_among_withdrawn=bounds(
            lambda t: t.after_first + t.after_second - t.helped_histories),
        withdrawn=bounds(lambda t: 2 * t.after_first + t.after_second),
        avoided=bounds(lambda t: t.avoided),
        withdrawn_without_hit=bounds(lambda t: 2 * t.after_first + t.after_second - t.avoided),
        still_harmful=bounds(lambda t: 17 - t.avoided),
        matched_random_expected_hits=list(map(str, bounds(random_hits))),
        matched_random_upper_expected_savings=str(12 * max(map(random_hits, counts))),
        saved_fees_by_lost_delivery_count={
            str(m): sorted(s for s, n in effects if m == n) for m in sorted({n for _, n in effects})},
        delivered=interval(ledger[P].delivered - lost for _, lost in effects),
        paid=interval(paid - s for s, _ in effects),
        loss_saved_vs_self=saved,
        extra_loss_vs_facts=[extra - saved[1], extra - saved[0]],
    )

def check_31(cells):
    rows = json.loads((SOURCE / "three-window-aggregates.json").read_bytes())
    records = [rows["methods"][P]["by_setting"][s] for s in CHANGED_MULTI]
    require([r["n"] for r in records] == [31, 32, 32])
    for k, r in zip(CHANGED_MULTI, records, strict=True):
        require(r["joint"] == r["n"] == r["memory_optimal"])
        require(r["memory_old"] == r["higher"] == 0)
        require(cells[k][F].delivered == 32 and r["facts_old"] == 0)
    require(cells[CHANGED_MULTI[0]][F].paid == 32 * 22)
    targets = records[1:]
    require(all(r["lower"] == 1 and r["excess"] == -4 for r in targets))
    return dict(observed_by_width=[r["n"] for r in records], observed_triggers=0,
                missing_two=1, later_harms_preventable=0, later_deliveries_lost=0,
                later_fee_savings_if_missing_triggers=[-8, 0])


def calculate():
    audit = json.loads(Path(__file__).with_name("measurement-fields.json").read_bytes())["job_audit"]
    require(audit["changed_multi_jobs"] == 96 and audit["low"] == 22 and audit["high"] == 34)
    require(audit["delivered_at_high"] == audit["delivered_at_low"] == 1)
    raw = json.loads((SOURCE / "main-aggregates.json").read_bytes())
    data = raw["models"]["gemini-3.5-flash-lite"]
    net, warnings, candidates = layouts(raw)
    events = adverse([cost_changes(data, s) for s in CHANGED_MULTI])
    ledgers = accounts()
    cells = ledgers["3.5"][0]
    totals = {a: sum_accounts(cells[k][a] for k in CHANGED_MULTI) for a in (F, P)}
    orders = schedule_counts()
    two = cells["2-changed"]
    shared = data["scientific"]["assigned"]["cells"]["2-changed"]["totals"][F]["old"]
    net_two = data["scientific"]["assigned"]["cells"]["2-changed"]["versus_facts"][P]
    require(net_two["joint_to_old"] == net_two["optimal_to_old"])
    shadow_fees = 22 * net_two["joint_to_old"] + 34 * shared

    def run(schedule, mode):
        counts = set().union(*(possible_counts(f, schedule, mode) for f in candidates))
        return evaluate(counts, events, totals)

    two_first = {}
    for mode in ("bill_two", "paired_two"):
        result = run(Counter({BITS: 32}), mode)
        lo, hi = result["histories_with_withdrawals"]
        require(lo == hi)
        target_gap = sum(cells[k][P].paid - cells[k][F].paid -
                         PENALTY * cells[k][F].missed for k in CHANGED_MULTI[1:])
        result["matched_random_expected_savings"] = str(Fraction(lo * target_gap, 32))
        two_first[mode] = result
    widths = {v: str(k) for k, v in DESIGN.items()}
    return dict(
        kind="offline_v64_anonymous_margin_bounds", penalty=PENALTY,
        gemini35=dict(
            widths=list(DESIGN), harms_per_history_histogram=net,
            warnings_per_history_histogram=warnings, compatible_warning_tables=len(candidates),
            reference={a: dict(delivered=b.delivered, paid=b.paid) for a, b in totals.items()},
            ordinary_two_fees={a: two[a].paid for a in totals},
            additional_facts_fee_if_only_warnings_double_billed=shadow_fees,
            hypothetical_two_first=two_first,
            scheduled_order_counts={"-".join(map(widths.get, k)): n for k, n in orders.items()},
            scheduled={m: run(orders, m) for m in ("bill_two", "first_bill")},
        ),
        gemini31=check_31(ledgers["3.1"][0]),
    )


if __name__ == "__main__":
    print(json.dumps(calculate(), indent=2, sort_keys=True))
