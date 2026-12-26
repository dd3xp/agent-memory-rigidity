"""Exact compatibility of the old-choice contrast under masked tariff records.

All inputs are public numerical problems and aggregate counts. Each job has
seven operations and a successful delivery in either arm of this example.
"""
from argparse import ArgumentParser
from collections import Counter
import csv
import json
from pathlib import Path

from .rebuild import PRICED, ROOT, require, tariff_counts


def prices(checks):
    """Use each block just once. Complementary orientations have identical price sets."""
    grids = {}
    for row in checks:
        if not (row["reversed_price"] and row["ledger"] == "growing" and row["width"] > 1):
            continue
        key = row["block"], row["width"], row["mirrored"]
        fees = row["costs"]
        require(key not in grids and len(set(fees.values())) == len(fees) == row["width"],
                "Repeated scene or nonunique charge")
        require(fees[row["prior"]] == max(fees.values()) == 34 and min(fees.values()) == 22,
                "Old choice or optimum changed")
        grids[key] = tuple(sorted(fees.values()))
    result = []
    for block in range(1, 7):
        for width in range(2, 5):
            first = grids.pop((block, width, False))
            require(first == grids.pop((block, width, True)), "Orientation affects charges")
            result.append(first)
    require(not grids, "Unexpected scenes")
    return result


def attainable(tasks):
    """Keep one unordered tariff histogram for each reachable (sum, old count)."""
    options = {(0, 0): ()}
    for fees in tasks:
        after = {}
        for (total, prior), witness in options.items():
            for fee in fees:
                key = total+fee, prior+int(fee == 34)
                after.setdefault(key, tuple(sorted((*witness, fee))))
        options = after
    return options


def contrasts(options, *, fixed=None, difference=None):
    """Projection onto the signed old count, concealing the individual charge in every scene."""
    by_cost = {}
    for total, old in options:
        by_cost.setdefault(total, set()).add(old)
    if fixed is not None:
        require(difference is None, "Select a single observation type")
        candidates = [fixed]
    elif difference is not None:
        candidates = [(x, x-difference) for x in by_cost if x-difference in by_cost]
    else:
        counts = set.union(*by_cost.values())
        return sorted({x-y for x in counts for y in counts})
    result = {x-y for a, b in candidates for x in by_cost.get(a, ()) for y in by_cost.get(b, ())}
    require(result, "Incompatible price restriction")
    return sorted(result)


def derive(root=ROOT):
    """Mask an all-delivered pilot. No imputation of missing fees in other studies."""
    bank = root/"identification-controls/price-reversal/control.json"
    tasks = prices(json.loads(bank.read_bytes())["checks"])
    with (root/PRICED/"outcomes.csv").open(encoding="utf-8") as stream:
        row = tariff_counts(list(csv.DictReader(stream)))["boxes"]["reversed_multiple"]
    totals, actual = [], []
    n = len(tasks)
    require(n == row["both_deliver"] == row["pairs"], "Example requires complete delivery")
    for arm in ("note", "off"):
        old = row[arm+"_only_old"]+row["both_old"]
        require(row[arm+"_best"]+old == n, "An intermediate charge needs a separate total")
        totals.append(22*n+12*old)
        actual.append(old)
    gap = row["joint_excess_difference"]
    require(totals[0]-totals[1] == gap, "Invoice mismatch")
    options = attainable(tasks)
    fees_only = contrasts(options, fixed=totals)
    observed = actual[0]-actual[1]
    require(observed in fees_only, "Observed contrast lost")
    baseline = totals[1]
    require(baseline == sum(min(t) for t in tasks), "This example requires a known optimal baseline")
    hist = {str(k): {str(x): y for x, y in sorted(Counter(options[totals[0], k]).items())} for k in fees_only}
    return dict(scenes=n, operations_per_arm=7*n, totals=totals, difference=gap,
                delivery_and_steps=contrasts(options), with_difference=contrasts(options, difference=gap),
                with_arm_totals=fees_only, with_individual_prices=[observed],
                compatible_workflow_histograms=hist, calls=0)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = derive()
    if args.output:
        with args.output.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(result, stream, sort_keys=True, indent=2)
            stream.write("\n")
    else:
        ref = ROOT/"identification-controls/price-visibility/sets.json"
        require(result == json.loads(ref.read_bytes()), "Identification sets changed")
        print("Masked comparisons reproduced from the public price grids and outcome counts.")
