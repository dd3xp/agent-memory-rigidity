"""Price alarms after delivery in the mixed v64 repricing queue.

Use anonymous margin constraints, with no answer-to-schedule linkage. Each
policy pays for its own trigger. Only later independent tasks may use facts.
"""
from collections import Counter
from itertools import product
import json
from pathlib import Path

from research.paper.bill_warning import (
    DESIGN, LOW, MID, adverse, check_31, interval, layouts,
)
from research.paper.distance_controls import graphs
from research.paper.forced_accounts import SOURCE, accounts, require, sum_accounts
from research.paper.forced_delivery import score_support
from research.paper.selective_memory import CHANGED_MULTI, F, P, PENALTY
from research.paper.shared_history import cost_changes
from rigidity_benchmark.awm64_design import replica
from rigidity_benchmark.awm64_window_public import HOLE

SINGLE = 8  # bit distinct from the three multi-solution bits
SLOTS = {1: SINGLE, **DESIGN}
SETTINGS = ("1-changed",) + CHANGED_MULTI
RULES = ("certificate", "bill", "bill_only_extra")


def orders():
    # v64 uses the job order of the two-arm design, then expands each block.
    counts = Counter(tuple(SLOTS[r["width"]] for r in g["sequence"][::2] if r["changed"])
                     for g in replica()["schedule"])
    require(counts.total() == 32 and all(set(o) == set(SLOTS.values()) and len(o) == 4
                                        for o in counts))
    return counts


def suffix(order, alerts):
    """Select only jobs strictly after the first alert."""
    unseen = sum(order)
    for bit in order:
        unseen -= bit
        if bit & alerts:
            return unseen
    return 0


def selected(rule, order, warning, failed):
    # At 34, a cheaper legal plan exists exactly on the multi-solution tasks
    # in this design. This equivalence is checked against the graph audit.
    certified = suffix(order, warning)
    blind = suffix(order, warning if failed else warning | SINGLE)
    require(certified & blind == certified and not ((certified ^ blind) & SINGLE))
    if rule == "certificate":
        return certified
    if rule == "bill":
        return blind
    require(rule == "bill_only_extra")
    return blind ^ certified


def transport(classes, schedule, rule):
    """Fill anonymous order capacities, allowing one failed self single.

    Each key keeps the remaining class multiplicities, whether the self
    rejection is still to place, whether it was recovered, the number of
    withdrawn singles and capped room for the three adverse multi outcomes.
    Hits, multi withdrawals and withdrawals on histories without warnings
    are separate additive statistics. Only their coordinate extrema are needed.
    """
    require(classes.total() == schedule.total() and all(h & w == h for h, w in classes))
    labels = tuple(classes)
    initial = (tuple(classes.values()), True, 0, 0, 0, 0)
    states = {initial: (0, 0, 0, 0, 0, 0)}
    for order in sorted(schedule.elements()):
        moves = {}
        for i, (harm, warning) in enumerate(labels):
            for failed in (False, True):
                cut = selected(rule, order, warning, failed)
                other = cut & ~warning
                n = (cut & ~SINGLE).bit_count()
                moves[i, failed] = (
                    int(bool(cut & SINGLE)), int(bool(other & LOW)), int(bool(other & MID)),
                    (harm & cut).bit_count(), n, 0 if warning else n,
                )
        following = {}
        for (left, need, recovered, singles, low, mid), bounds in states.items():
            for i, count in enumerate(left):
                if not count:
                    continue
                rest = left[:i] + (count - 1,) + left[i + 1:]
                for failed in ((False, True) if need else (False,)):
                    s, a, b, h, n, z = moves[i, failed]
                    key = (rest, need and not failed, recovered + failed*s,
                           singles + s, min(1, low+a), min(2, mid+b))
                    lo, hi, least, most, few, many = bounds
                    next_bounds = (lo+h, hi+h, least+n, most+n, few+z, many+z)
                    prev = following.get(key)
                    if prev is None:
                        following[key] = next_bounds
                    else:
                        following[key] = tuple(fn(x, y) for fn, x, y in zip(
                            (min, max)*3, next_bounds, prev, strict=True))
        states = following
    return {(gain, singles, low, mid, *bounds)
            for (left, need, gain, singles, low, mid), bounds in states.items()
            if not need and not any(left)}


def adjustments(gain, singles, low, mid, events):
    # The facts-only single rejection lies on a different history from the
    # self rejection. It can be inside only if a successful self single was cut.
    # The unselected complement always has room for every unused exception.
    for lost in range(1 + int(singles > gain)):
        for mask in product((0, 1), repeat=3):
            placed = [e for e, take in zip(events, mask, strict=True) if take]
            counts = Counter(e[0] for e in placed)
            if counts[LOW] <= low and counts[MID] <= mid:
                # Savings on a recovered single are 28-34. A lost one saves 34-32.
                yield (2*lost - 6*gain - sum(e[1] for e in placed),
                       gain - lost, sum(e[2] for e in placed))


def assess(tables, schedule, rule, events, ref):
    # A job at the head of a queue cannot be withdrawn. Even placing all six
    # warnings there leaves enough non-warning slots to park unused charges.
    first = Counter(order[0] for order in schedule.elements())
    require(first[LOW] >= 7 and first[MID] >= 8)
    rows = set().union(*(transport(t, schedule, rule) for t in tables))
    effects = set()
    for gain, single, low, mid, h0, h1, *_ in rows:
        require(single <= 8)
        for h in (h0, h1):
            for saving, forced_change, lost in adjustments(gain, single, low, mid, events):
                effects.add((12*h + saving, forced_change, lost))
    fees = interval(fee for fee, _, _ in effects)
    losses = interval(fee + PENALTY*(delta-lost) for fee, delta, lost in effects)
    deliveries = interval(delta-lost for _, delta, lost in effects)
    out = dict(
        multi_withdrawn=[min(t[6] for t in rows), max(t[7] for t in rows)],
        multi_withdrawn_no_multi_warning_history=[min(t[8] for t in rows), max(t[9] for t in rows)],
        singles_withdrawn=interval(t[1] for t in rows),
        avoided=[min(t[4] for t in rows), max(t[5] for t in rows)],
        single_delivery_change=interval(t[1] for t in effects),
        multi_deliveries_lost=interval(t[2] for t in effects),
        delivery_change=deliveries, saved_fees=fees, saved_loss=losses,
        fee_savings_by_delivery_change={
            str(d): interval(f for f, a, b in effects if a-b == d)
            for d in sorted({a-b for _, a, b in effects})},
    )
    if rule != "bill_only_extra":
        out.update(
            delivered=interval(ref[P]["delivered"] + d for d in deliveries),
            paid=interval(ref[P]["paid"] - x for x in fees),
            loss=interval(ref[P]["loss"] - x for x in losses),
            saved_loss_vs_facts=interval(ref[F]["loss"] - ref[P]["loss"] + x for x in losses),
        )
    if rule == "certificate":
        # One positive check on each of the eight flagged histories. Add a
        # check on every paid 34 single still using self, even on the last job.
        out["candidate_checks"] = interval(4*(8 + 31 - s + g) for g, s, *_ in rows)
    return out


def references(ledger):
    result = {}
    for a in (P, F):
        r = sum_accounts(ledger[k][a] for k in SETTINGS)
        result[a] = dict(observed=r.observed, delivered=r.delivered, paid=r.paid,
                         loss=r.paid + PENALTY*r.missed)
    return result


def evaluate_35(ledger, pairs, schedule, audit):
    raw = json.loads((SOURCE / "main-aggregates.json").read_bytes())
    branch = raw["models"]["gemini-3.5-flash-lite"]
    single = pairs[SETTINGS[0]][P]
    require((single["paired"], single["both"], single["gained"], single["lost"]) ==
            (32, 30, 1, 1))
    require(branch["game_bills"][SETTINGS[0]][P] == [1020, 1020, 34, 34, 32, 28])
    tables = layouts(raw)[2]
    for table in tables:
        require(table[0, 0] == 24 and all(bool(h) == bool(w) for h, w in table))
        require(all(sum(n for (_, w), n in table.items() if w & b) == 6
                    for b in DESIGN.values()))
    events = adverse([cost_changes(branch, s) for s in CHANGED_MULTI])
    ref = references(ledger)
    results = {mode: assess(tables, schedule, mode, events, ref) for mode in RULES}
    cert = results["certificate"]
    # Use the existing pre-submission audit as a separate comparison. All 8
    # first warnings are paid under the certificate policy, including last jobs.
    require(audit["paid"] == ref[P]["paid"] and audit["avoidable_bills"] == 18
            and audit["forced_bills"] == 31 and audit["delivered"] == 127)
    edited = audit["edited"] + PENALTY*(audit["observed"] - audit["delivered"])
    comparison = dict(
        self_repaired_before_commit_loss=edited,
        pre_commit_candidate_checks=audit["extra_candidate_checks"],
        additional_checks_vs_certificate=interval(
            audit["extra_candidate_checks"]-x for x in cert["candidate_checks"]),
        saved_loss_vs_certificate=interval(x-edited for x in cert["loss"]),
        first_warnings=8, first_harms=interval(17-h for h in cert["avoided"]),
    )
    return dict(reference=ref, **results, timing_comparison=comparison)


def evaluate_31(ledger, schedule, later):
    """Retain the gap. Give separate observed and contract-conditional results."""
    report = json.loads((SOURCE / "three-window-aggregates.json").read_bytes())
    require(report["period_counts"] == [7, 2, 1013] and HOLE[P] == SETTINGS[1])
    # The second gap is the 11th main slot. Four arms per task, round-robin
    # over all 32 histories: this must be in a first round, before any cut.
    before_first, before_second, _ = report["period_counts"]
    require(before_first + 1 + before_second + 1 <= 4 * schedule.total())
    require(check_31(ledger)["observed_triggers"] == 0)
    ref = references(ledger)
    p, f = ref[P], ref[F]
    single = ledger[SETTINGS[0]]
    require((single[P].delivered, single[P].paid, single[F].delivered,
             single[F].failed_bill) == (32, 1088, 29, 90))
    require((p["observed"], p["delivered"], f["observed"], f["delivered"]) ==
            (127, 127, 128, 125))
    # Missing self answer has a known 22 counterpart. With no verified alarm
    # there, both isolated +4 facts penalties may land inside or outside the cut.
    require(all(1 < later[b] < 31 for b in (MID, DESIGN[16])))
    suffix_size = later.total()
    observed = dict(
        certificate_candidate_checks=4*single[P].delivered, jobs=127, facts_paid=f["paid"]-22, facts_delivered=f["delivered"]-1,
        matched_facts_loss=f["loss"]-22,
        certificate_multi_withdrawn=0, bill_multi_withdrawn=suffix_size,
        singles_withdrawn=0, avoided=0, both_delivered=p["delivered"],
        certificate_paid=p["paid"], bill_paid=[p["paid"], p["paid"]+8],
        certificate_saved_vs_facts=f["loss"]-22-p["loss"],
        bill_saved_vs_facts=[f["loss"]-22-p["loss"]-8, f["loss"]-22-p["loss"]],
    )
    rejects = [x.bill for x in score_support(SETTINGS[0]) if x.unfilled]
    charges = {a for a, b, c in product(rejects, repeat=3) if a+b+c == 90}
    # If the first missing answer warned, both policies cut the other three
    # jobs there. Only the intervening multi jobs add to the original bill cut.
    increments = {o.index(SINGLE)-1 for o in schedule if o[0] == LOW}
    support = score_support(SETTINGS[1])
    potential = {}
    for alarm in (False, True):
        losses = {p["loss"]+x.at(PENALTY) for x in support
                  if (x.bill == 34 and not x.unfilled) == alarm}
        extra_forced = {0} | ({r+PENALTY-34 for r in charges} if alarm else set())
        extra_multi = {0, 4, 8}
        # These are outer limits over a missing answer and unknown placements.
        bounds = {}
        for name in ("certificate", "bill"):
            multi = extra_multi if alarm or name == "bill" else {0}
            total = {x+y+z for x, y, z in product(losses, extra_forced, multi)}
            if name == "bill":
                withdrawn = interval(suffix_size+i for i in (increments if alarm else {0}))
            else:
                withdrawn = [2*int(alarm)]*2
            bounds[name] = dict(loss=interval(total), multi_withdrawn=withdrawn,
                                saved_vs_facts=interval(f["loss"]-a for a in total),
                                extra_vs_self=interval(a+b for a, b in product(extra_forced, multi)))
        potential["would_warn" if alarm else "no_warning"] = dict(
            **bounds, self_loss=interval(losses), singles_withdrawn=int(alarm),
            possible_lost_singles=[0, int(alarm)], avoided=0, extra_bill_loss_vs_certificate=[0, 8])
    return dict(reference_observed=ref, no_signal_on_missing=observed,
                conditional_full_bounds=potential, single_rejection_fee=interval(charges))


def calculate():
    schedule = orders()
    # Verify the current-task witness using the public job generator only.
    require(Counter(w for w, _ in graphs()) == {w: 32 for w in SLOTS})
    audit = json.loads(Path(__file__).with_name("distance-controls.json").read_bytes())
    later = Counter(b for o in schedule.elements() for b in o[o.index(SINGLE)+1:])
    ledgers = accounts()
    return dict(
        kind="v64_anonymous_mixed_price_alarm_bounds", penalty=PENALTY,
        forced_position_counts=[sum(n for o, n in schedule.items() if o[i] == SINGLE)
                                for i in range(4)],
        after_forced_by_width={str(w): later[b] for w, b in DESIGN.items()},
        gemini35=evaluate_35(*ledgers["3.5"], schedule, audit["ordinary_fees"]["3.5"][P]),
        gemini31=evaluate_31(ledgers["3.1"][0], schedule, later),
    )


if __name__ == "__main__":
    print(json.dumps(calculate(), indent=2, sort_keys=True))
