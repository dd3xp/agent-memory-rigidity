"""Offline arithmetic checks for v61 public summaries. No model, text or row data."""

import json
from pathlib import Path

from . import timing61_bill as bill
from . import timing61_both as both


DIRECTORY = Path(__file__).resolve().parents[1]/"research"/"benchmark-results"/"release-v61-inspection-timing"
GAPS = ("first_gap", "second_gap", "final_gap")
ARMS = ("facts", "procedure")
ARM = set(("delivered entered inspect_first pay_old_first pay_other_first inspect_second waive "
           "inspected old_both changed_to_best correct_split optimum completed_cost incomplete_cost "
           "forced_paid first_gap second_gap final_gap").split())
PAIR = set(("observed forward reverse net missing other_observed joint joint_gap first_gap "
            "second_gap final_gap forward_costlier reverse_costlier facts_only procedure_only neither").split())


def require(ok):
    if not ok:
        raise ValueError("Aggregate v61 accounting failed")


def check_arm(a, n, start, d):
    require(set(a) == ARM and all(type(x) is int and x >= 0 for x in a.values()))
    arrived, done = a["entered"], a["delivered"]
    require(done <= arrived <= n)
    initial = a["inspect_first"]
    paid = a["pay_old_first"] + a["pay_other_first"]
    later = a["inspect_second"] + a["waive"]
    require(a["inspected"] == initial + a["inspect_second"] <= n)
    require(initial == paid == 0 if start == "assigned" else initial + paid == arrived)
    require(later == arrived if start == "assigned" else later <= paid)
    require(done <= initial + later)
    require(a["correct_split"] <= min(a["changed_to_best"], a["inspected"]))
    require(a["changed_to_best"] + a["old_both"] <= done)
    floor = both.FLOORS[start][bill.D.index(d)]
    penalty = sum(a[k] for k in GAPS)
    require(a["optimum"] <= done)
    require(a["completed_cost"] == done*floor+penalty)
    require((done == a["optimum"]) == (penalty == 0))
    require(2*(done-a["optimum"]) <= penalty and all(a[k] % 2 == 0 for k in GAPS))
    require(a["completed_cost"] <= done*(102+2*d))
    require(a["forced_paid"] == 28*n*int(start == "assigned"))
    require(a["incomplete_cost"] <= 32*(n-done) and a["incomplete_cost"] % 4 == 0)
    if start == "assigned":
        require(a["first_gap"] == 0)
        # The system advance remains on every unfinished invoice.
        require(a["incomplete_cost"] >= 28*(n-done))
        wrong, unit = (a["waive"], 4) if d == 4 else (a["inspect_second"], 2)
        require(max(0, wrong-(arrived-done))*unit <= a["second_gap"] <= wrong*unit)
        require(a["optimum"] <= (a["correct_split"] if d == 4 else a["old_both"]))
    else:
        prices = bill.floors(d)
        other = [v-floor for key, v in prices.items()
                 if len(key) == 1 and key[0] not in (bill.LOOK, bill.OLD)]
        old = prices[(bill.OLD,)]-floor
        low = a["pay_old_first"]*old + a["pay_other_first"]*min(other)
        high = a["pay_old_first"]*old + a["pay_other_first"]*max(other)
        require(max(0, low-(arrived-done)*max(old, *other)) <= a["first_gap"] <= high)
        require(a["optimum"] <= min(initial, a["correct_split"]))


def check_cell(cell, n, start, d):
    require(set(cell) == {*ARMS, "pairs"})
    f, p = (cell[k] for k in ARMS)
    for a in (f, p):
        check_arm(a, n, start, d)
    m = cell["pairs"]
    require(set(m) == PAIR and all(type(v) is int for v in m.values()))
    require(all(v >= 0 for k, v in m.items() if k not in (*GAPS, "net", "joint_gap")))
    require(m["observed"] + m["missing"] == n)
    require(m["observed"] == m["forward"] + m["reverse"] + m["other_observed"])
    require(m["net"] == m["forward"]-m["reverse"])
    for k in ("forward", "reverse"):
        require(m[k+"_costlier"] <= min(m[k], m["joint"]))
    require(m["joint"] <= m["observed"])
    require(m["joint"] + m["facts_only"] == f["delivered"])
    require(m["joint"] + m["procedure_only"] == p["delivered"])
    require(m["joint"] + m["facts_only"] + m["procedure_only"] + m["neither"] == n)
    require(m["joint_gap"] == sum(m[k] for k in GAPS))
    for k in GAPS:
        require(-f[k] <= m[k] <= p[k] and m[k] % 2 == 0)
        if not (m["facts_only"] or m["procedure_only"]):
            require(m[k] == p[k] - f[k])
    return m


def verify(primary, allocation, repeated):
    """Check public identities and screens, without claiming to reproduce private trajectories."""
    n = primary["retained"]
    require(set(primary) == {"retained", "candidates", "cells", "screenings", "pairs",
                             "timing_screen", "cost_screen"})
    require(type(n) is int and 2 <= n <= primary["candidates"] == 8 and primary["pairs"] == 4*n)
    require(set(primary["cells"]) == {f"{s}-{d}" for s in bill.STARTS for d in bill.D})
    require(set(primary["screenings"]) == set(bill.STARTS))
    require(both.verify(repeated, allocation, primary))
    for start in bill.STARTS:
        pairs = [check_cell(primary["cells"][f"{start}-{d}"], n, start, d) for d in bill.D]
        info = primary["screenings"][start]
        require(info["incomplete_delivery"] == allocation[start]["incomplete"])
        require(0 <= info["incomplete_choices"] <= info["incomplete_delivery"] <= n)
        for key, miss, stat in (("choices", "incomplete_choices", "net"),
                                ("costs", "incomplete_delivery", "joint_gap")):
            counts = info[key]
            require(set(counts) == {"positive", "negative", "zero", "net"})
            require(all(type(x) is int for x in counts.values()))
            require(all(counts[k] >= 0 for k in ("positive", "negative", "zero")))
            require(counts["positive"] + counts["negative"] + counts["zero"] == n-info[miss])
            if not info[miss]:
                require(counts["net"] == sum(p[stat] for p in pairs))
            if not (counts["negative"] or counts["positive"]):
                require(counts["net"] == 0)
            if not counts["negative"] and counts["positive"]:
                require(counts["net"] > 0)
            if not counts["positive"] and counts["negative"]:
                require(counts["net"] < 0)
    free = primary["screenings"]["free"]
    signs = free["choices"]
    comparisons = [primary["cells"][f"free-{d}"]["pairs"] for d in bill.D]
    timing = (n == 8 and free["incomplete_choices"] == 0 and signs["positive"] >= 3
              and signs["positive"] > signs["negative"] and signs["net"] > 0
              and all(p["forward"] >= p["reverse"] for p in comparisons))
    cost = (timing and free["incomplete_delivery"] == 0 and free["costs"]["net"] > 0
            and any(p["forward_costlier"] > 0 for p in comparisons))
    require(primary["timing_screen"] is timing and primary["cost_screen"] is cost)
    return dict(pairs=n*4, histories=n, timing_screen=timing, cost_screen=cost)


def check(directory=DIRECTORY):
    files = ["aggregates.json", "price-audit/summary.json", "two-prices/summary.json"]
    return verify(*(json.loads((directory/p).read_bytes()) for p in files))


if __name__ == "__main__":
    print(json.dumps(check(), sort_keys=True))
