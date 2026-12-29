"""Cross-check the price-rank diagnostic without solver traces."""
from collections import Counter
from itertools import product
import json
from pathlib import Path
from unittest import TestCase

from research.paper.old_vs_peak import (
    PICKS, calculate, fee_support, identified, load, pair_counts, stable_peak_counts,
)


def assignments(row, prices, n):
    for values in product([None, *prices], repeat=n):
        billed = [x for x in values if x is not None]
        if (len(billed) == row["delivered"] and sum(billed) == row["delivered_work"]
                and billed.count(14) == row["optimal"] and billed.count(18) == row["old"]):
            yield values


def direct(cell, prices):
    """Keep only the total bills and directional counts needed on this release."""
    ways = set()
    for f in assignments(cell["facts"], prices, cell["n"]):
        for m in assignments(cell["procedure"], prices, cell["n"]):
            common = [(x, y) for x, y in zip(f, m) if x and y]
            if len(common) != cell["joint"]:
                continue
            if sum(y - x for x, y in common) != cell["paid_gap"]:
                continue
            if sum(x == y for x, y in common) != cell["joint_ties"]:
                continue
            if sum(x < y for x, y in common) != cell["facts"]["lower"]:
                continue
            if any(sum(x == 18 and y < x for x, y in pairs) != cell[arm]["old_vs_cheaper"]
                   for arm, pairs in [("facts", common), ("procedure", [(b, a) for a, b in common])]):
                continue
            if any(sum(x == 18 and y > x for x, y in pairs) != cell[arm]["old_vs_dearer"]
                   for arm, pairs in [("facts", common), ("procedure", [(b, a) for a, b in common])]):
                continue
            gaps = Counter()
            for x, y in common:
                if x != y:
                    gaps["old" if 18 in (x, y) else "peak" if 22 in (x, y) else "neither"] += y - x
            ways.add((f.count(22), m.count(22), gaps["old"], gaps["peak"], gaps["neither"]))
    return ways


class OldVsPeak(TestCase):
    def test_stable_envelope_with_misses_and_different_menus(self):
        menus = [{22, 26, 34}, {22, 28, 34}, {22, 26, 30, 34}]
        observed = {}
        for answer in product(*([None, *m] for m in menus)):
            bills = [x for x in answer if x is not None]
            key = len(bills), bills.count(22), sum(bills)
            observed.setdefault(key, set()).add(bills.count(34))
        for key, values in observed.items():
            self.assertEqual(stable_peak_counts(menus, *key), values)
        with self.assertRaises(ValueError):
            stable_peak_counts(menus, 2, 0, 63)

    def test_ambiguity_is_not_resolved_by_a_tie_break(self):
        # Both 19+22 and 20+21 give a 41-unit total against two 14s.
        common = dict(old=0, delivered=2, old_vs_cheaper=0, old_vs_dearer=0, old_vs_failure=0)
        cell = dict(n=2, joint=2, paid_gap=13, joint_ties=0,
                    facts=dict(common, optimal=2, delivered_work=28, joint_work=28, lower=2),
                    procedure=dict(common, optimal=0, delivered_work=41, joint_work=41, lower=0))
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            identified(cell, {14, 18, 19, 20, 21, 22})

    def test_joint_fees_exclude_misses_and_keep_overlap_separate(self):
        counts = pair_counts((None, 18, 14), (22, 22, 18))
        self.assertEqual((counts["outside_joint"], counts["joint"], counts["gap"]), (1, 2, 8))
        self.assertEqual((counts["both_gap"], counts["old_gap"], counts["peak_gap"]), (4, 4, 0))

    def test_three_pick_counts_against_direct_bill_products(self):
        groups = load(PICKS / "plan.json")["schedule"]
        for cell in load(PICKS / "aggregates.json")["cells"]:
            if cell["changed"] and cell["width"] > 1:
                prices = fee_support(groups, cell)
                counts = identified(cell, prices)
                self.assertEqual(counts["both_gap"], 0)
                self.assertEqual(direct(cell, prices), {
                    (counts["facts_peak"], counts["procedure_peak"], counts["old_gap"],
                     counts["peak_gap"], counts["neither_gap"])
                })

    def test_release(self):
        result = calculate()
        snapshot = Path(__file__).resolve().parents[1] / "research/paper/old-vs-peak.json"
        self.assertEqual(result, json.loads(snapshot.read_bytes()))
        self.assertEqual(result["v64"]["procedure_repeat_old_bounds"], [17, 18])
        self.assertEqual(result["v64"]["arms"]["procedure"]["stable_peak_max"], 0)
        self.assertEqual(result["v64"]["arms"]["procedure"]["changed_peak_and_old"], 18)
        self.assertEqual(result["v64"]["arms"]["awm_rule"]["stable_peak_max"], 1)
        self.assertEqual(result["v46"]["repeated_now_cheapest"], 7)
        self.assertEqual(result["v46"]["by_price"]["changed"]["only_costly_history"], 0)
        parts = result["v54"]["unequal_pairs"]
        self.assertEqual(parts["old"], dict(more=1, less=1, gap=0))
        self.assertEqual((parts["peak"]["gap"], parts["neither"]["gap"]), (8, 9))
