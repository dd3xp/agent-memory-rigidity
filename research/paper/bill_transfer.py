"""Use public v47 recurrence to check the v64 warning on another practice run."""
from collections import Counter
from fractions import Fraction
import json
from pathlib import Path

from research.paper.bill_warning import BITS, interval, possible_counts, schedule_counts
from research.paper.forced_accounts import SOURCE, require
from research.paper.selective_memory import F, P, PENALTY

PREVIOUS = SOURCE.parent / "release-v47-openness"


def load(name):
    return json.loads((PREVIOUS / name).read_bytes())


def margins(cells, rec):
    """Establish which old choices were faced with successful minimum charges."""
    widths = (2, 8, 16)
    require(set(cells) == set(widths))
    for w in widths:
        row = cells[w]
        require(row["n"] == 32 and row["changed"] and row["width"] == w)
        joint = row["joint_spending"]
        for a, other in ((P, "procedure_more"), (F, "facts_more")):
            t = row["arms"][a]
            require(t["absent"] == 0 and t["delivered"] - t["optimal"] == joint[other])
            require(t["old"] == row["old_choice"][a+"_only"])
        # A more expensive delivered proposal is always nonoptimal. Equality
        # exhausts each arm's nonoptima, leaving no coincidence or unpaired one.
        require(row["arms"][P]["delivered"] == 32)
        require(row["arms"][F]["delivered"] == joint["pairs"])
    sizes = [cells[w]["arms"][P]["old"] for w in widths]
    require([cells[w]["arms"][F]["old"] for w in widths] == [0, 1, 0])
    require(rec["histories"] == 32 and rec["changed_multiple_only"])
    section = rec["recurrence"][P]
    require(all(min(row["low_only"], row["high_only"]) == 0 for row in section["overlap"]))
    overlap = {(x["low"], x["high"]): x["both"] for x in section["overlap"]}
    low, mid, high = sizes
    require(overlap == {(2, 8): mid, (2, 16): high, (8, 16): mid})
    require(0 <= mid <= high <= low <= 32)
    freq = [32-low, low-high, high-mid, mid]
    require(freq == section["reuse_0_1_2_3"])
    # A negative net with only one facts warning implies zero self warnings
    # on that history, so withdrawal cannot convert that case to a reverse.
    require(rec["net_old_count_by_writer"] == dict(higher=low, lower=1, same=31-low))
    return Counter({(0, 0): freq[0], (4, 4): freq[1], (5, 5): freq[2], (7, 7): freq[3]})


def ledger(cells):
    """Isolate the non-old residual and the one failed facts bill."""
    for w in (2, 8, 16):
        row = cells[w]
        n = row["joint_spending"]["pairs"]
        for arm in (F, P):
            t = row["arms"][arm]
            non_old = t["delivered"] - t["optimal"] - t["old"]
            extra = row["joint_spending"]["regret"][arm] - 12*t["old"]
            expected = {(P, 8): (1, 4), (F, 16): (2, 8)}.get((arm, w), (0, 0))
            require((non_old, extra) == expected)
            if w != 16 or arm != F:
                require(t["price"] == t["delivered"]*22 + t["old"]*12 + extra)
        require(n == (31 if w == 16 else 32))
    last = cells[16]
    joint_facts = 31*22 + last["joint_spending"]["regret"][F]
    failure = last["arms"][F]["price"] - joint_facts
    require(failure == 24)
    return {a: sum(row["arms"][a]["price"] for row in cells.values()) for a in (F, P)}


def check_orders(layout, orders, fees):
    rows = possible_counts(layout, orders, "first_bill")
    require({r.avoided for r in rows} == {16})
    random = []
    effects = set()
    for r in rows:
        a, b = r.after_first, r.after_second
        random.append(Fraction(a*r.harmful_second + (a+b)*r.harmful_last, 32))
        spare_eight = r.mid_residual
        spare_last = 2*a+b-r.avoided-spare_eight
        require(r.low_residual == 0 and 0 <= spare_eight <= 3 and 0 <= spare_last <= 1)
        # At most one spare width-16 slot. The two premiums sum to 8 and are
        # positive even numbers. A lost delivery replaces 22 by 24.
        possibilities = [(0, 0)]
        if spare_last:
            possibilities.extend([(2, 0), (4, 0), (6, 0), (2, 1)])
        for bonus in ([0, 4] if spare_eight else [0]):
            effects.update((12*r.avoided+bonus-charge, lost) for charge, lost in possibilities)
    saved = interval(s - PENALTY*n for s, n in effects)
    gap = fees[P] - fees[F] - PENALTY
    return dict(
        actions=interval(2*r.after_first+r.after_second for r in rows),
        histories=interval(r.after_first+r.after_second for r in rows),
        histories_helped=interval(r.helped_histories for r in rows),
        prevented=16, reverse_activations=0,
        matched_random_expected_hits=list(map(str, interval(random))),
        paid=interval(fees[P]-s for s, _ in effects),
        delivered=interval(96-n for _, n in effects),
        fee_savings_by_lost_delivery_count={
            str(k): sorted(s for s, n in effects if n == k) for k in (0, 1)},
        savings_vs_self=saved, extra_loss_vs_facts=[gap-saved[1], gap-saved[0]])


def calculate():
    cells = {c["width"]: c for c in load("counts.json")["cells"] if c["changed"] and c["width"] > 1}
    rec = load("recurrence.json")
    layout = margins(cells, rec)
    fees = ledger(cells)
    require(PENALTY == 20 and layout == Counter({(0, 0): 22, (4, 4): 1, (5, 5): 2, (7, 7): 7}))
    totals = {a: sum(c["arms"][a]["old"] for c in cells.values()) for a in fees}
    require(totals == {F: 1, P: 26})
    # schedule_counts verifies the v47 public plan pin. Its geometry is also
    # the one checked for all drafts by distance_controls.py.
    proof = json.loads(Path(__file__).with_name("distance-controls.json").read_bytes())
    require(proof["ordinary_jobs"] == 128)
    for row in proof["synthetic"]["widths"].values():
        require(row["original"]["disjoint"] == {"22": 32})
    return dict(kind="v47_same_orders_separate_histories_offline", penalty=PENALTY,
                bills=fees, accepted_old=totals,
                scheduled=check_orders(layout, schedule_counts(), fees),
                two_first=check_orders(layout, Counter({BITS: 32}), fees),
                draft_edit_bills={a: fees[a]-12*totals[a] for a in fees})


if __name__ == "__main__":
    print(json.dumps(calculate(), indent=2, sort_keys=True))
