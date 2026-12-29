"""Verify the v68 text and figure using only the settled anonymous release."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from research.rollup_context_overlap import ranges
from research.rollup_context_public import decode
from research.rollup_context_release import artifacts
from research.rollup_context_review import LAYOUTS, STARTS


def check(ok):
    if not ok:
        raise ValueError("Recheck the published v68 comparison")


def recurring(panel, bounds):
    """The two layout-to-near tables rule out an unobserved near choice here."""
    arm = panel["arms"]["procedure"]
    moves = arm["moves"]
    old = [arm["layouts"][tag]["counts"]["old"] for tag in LAYOUTS]
    near_old = old[2]
    for tag, count in zip(STARTS, old[:2], strict=True):
        t = moves[tag + "_minus_near"]["transitions"]
        check(t["old"]["old"] == near_old)
        check(t["old"]["other"] + t["old"]["old"] == count)
        check(t["other"]["rejected"] == 2)
        for ref in ("facts", "awm_rule"):
            key = "procedure_minus_" + ref
            both = panel["contrasts"][tag][key]["transitions"]
            check(both["old"]["other"] == count)
    together = moves["compact_minus_early"]["transitions"]["old"]["old"]
    check(old == [7, 6, 1] and together == 3)
    check(bounds["111"]["with_both_controls"] == (1, 1))
    check(bounds["110"]["with_both_controls"] == (2, 3))
    # Every near-old is in both earlier old sets. No earlier old is rejected
    # at near. The combined earlier-old set has exactly nine later switches.
    union = sum(old[:2]) - together
    check((union, union - near_old, together - near_old) == (10, 9, 2))


def reproduce(tables_only):
    raw = (HERE / "summary.json").read_bytes()
    packet = decode(raw, synthetic=False)
    bounds = ranges(packet, synthetic=False)
    prices = packet["data"]["summary"]["by_price"]
    for tag, expected in (("stable", (285, 0, 3, 72)), ("changed", (283, 16, 5, 126))):
        cells = [cell for a in prices[tag]["arms"].values() for cell in a["layouts"].values()]
        counts = [c["counts"] for c in cells]
        high = "old" if tag == "changed" else "other"
        check((sum(x["old"] + x["other"] for x in counts), sum(x[high] for x in counts),
               sum(x["rejected"] for x in counts), sum(c["rejected_cost"] for c in cells)) == expected)
    panel = prices["changed"]
    recurring(panel, bounds["changed"])
    arm = panel["arms"]["procedure"]
    bills = [arm["layouts"][tag] for tag in LAYOUTS]
    paid = [x["delivered_cost"] + x["rejected_cost"] for x in bills]
    failures = [x["counts"]["rejected"] for x in bills]
    check(paid == [790, 776, 726] and failures == [1, 0, 2])
    check([paid[i] - paid[2] == k * (failures[2] - failures[i])
           for i, k in enumerate([64, 25])] == [True, True])
    for start, expected in zip(STARTS, [(28, 72, 0, .0625, [3, 8]),
                                        (30, 60, 12, .4375, [2, 5])], strict=True):
        gap = panel["gaps"][start]
        eff = gap["effect"]
        self_bill, action_bill = (gap["on_four"][k]["left_extra_cost"]
                                  for k in ("procedure", "awm_rule"))
        check((eff["four_delivered"], self_bill, action_bill, eff["adjusted"],
               eff["old_count_bounds"]) == expected and eff["worst_adjusted"] == 1)
    for name, data in artifacts(raw, synthetic=False, tables_only=tables_only).items():
        check((HERE / name).read_bytes() == data)
    print("Anonymous choices, paired bills, robustness limits and release files match.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--tables-only", action="store_true")
    reproduce(parser.parse_args().tables_only)
