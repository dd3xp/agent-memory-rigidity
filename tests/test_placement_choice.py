"""Tariff matching, failures and conditional comparisons for the two layout studies."""
from fractions import Fraction
from itertools import product
import json
from pathlib import Path
import unittest

from research.paper import placement_choice as choice


class Pairing(unittest.TestCase):
    def test_all_pairs_of_three_layout_masks(self):
        # Two synthetic histories, comparing intersection with an explicit set.
        masks = choice.MASKS
        zero = masks[0]
        full = masks[-1]
        for a, b in product(masks, repeat=2):
            grid = [[0]*len(masks) for _ in masks]
            for x, y in ((a, b), (zero, full)):
                grid[masks.index(x)][masks.index(y)] += 1
            pairs, cap = choice.v69_overlap(grid, 2)
            both = {i for i in range(3) if a[i] == b[i] == 1}
            self.assertEqual(cap, int(bool(both)))
            for i in (0, 2):
                edge = pairs[choice.PLACES[i]]
                self.assertEqual(edge["left"], int(i in both))
                self.assertEqual(edge["right"], int(1 in both))
                self.assertEqual(edge["improved"], int(i not in both and 1 in both))
                self.assertEqual(edge["worsened"], int(i in both and 1 not in both))

    def test_stable_miss_changes_only_the_identified_pair(self):
        stable = {"rejected": {"old": 1}, "old": {"old": 2}}
        changed = {"other": {"other": 2, "old": 1}}
        result = choice.v68_overlap(stable, changed, {"None": {"0": 1}}, 3)
        self.assertEqual((result["left"], result["right"], result["improved"]), (2, 2, 1))
        second = choice.v68_overlap(stable, changed, {"None": {"1": 1}}, 3)
        self.assertEqual((second["left"], second["right"], second["improved"]), (2, 2, 0))

    def test_ambiguous_zero_is_not_counted_as_low(self):
        stable = {"old": {"old": 1, "rejected": 1}}
        changed = {"old": {"old": 1}, "other": {"other": 1}}
        with self.assertRaises(ValueError):
            choice.v68_overlap(stable, changed, {"None": {"0": 1}}, 2)

    def test_missing_crossing_fails_closed(self):
        with self.assertRaises(ValueError):
            choice.v68_overlap({"old": {"old": 1}}, {"other": {"other": 1}},
                               {"None": {"1": 1}}, 1)
        with self.assertRaises(ValueError):
            choice.low_pair({(0, 1): 2, (1, 1): -1}, 1)

    def test_a_rejection_is_paid_and_not_low(self):
        cell = dict(counts=dict(old=1, other=2, rejected=1, absent=0, unknown=0),
                    delivered_cost=78, rejected_cost=24)
        self.assertEqual(choice.cost(cell, "changed", 4), dict(low=2, paid=102, missed=1))
        cell["counts"]["unknown"] = 1
        with self.assertRaises(ValueError):
            choice.cost(cell, "changed", 5)


class FixedRule(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = choice.calculate()
        cls.old = cls.data["v68"]
        cls.new = cls.data["v69_by_control"]

    def test_snapshot(self):
        path = Path(choice.__file__).with_name("placement-choice.json")
        self.assertEqual(self.data, json.loads(path.read_bytes()))

    def test_old_overlap_and_hindsight(self):
        p = self.old["arms"]["procedure"]
        add, move = (p["moves_to_near"][tag] for tag in ("compact", "early"))
        self.assertEqual((add["improved"], add["worsened"], add["left"]), (7, 2, 24))
        self.assertEqual((move["improved"], move["worsened"], move["left"]), (5, 2, 26))
        self.assertEqual(self.old["self_limits"], dict(
            best_fixed=29, one_layout_per_tariff=29, hindsight_per_history=31, histories=32))

    def test_new_strata_never_mixed(self):
        for key, group in self.new.items():
            self.assertEqual(set(group["arms"]), {"procedure", key})
            self.assertEqual(group["self_limits"]["histories"], 18)
            self.assertEqual(group["self_limits"]["hindsight_per_history"], 18)
        control = self.new["awm_rule"]["arms"]["awm_rule"]["layouts"]["near"]
        self.assertEqual((control["stable"]["low"], control["changed"]["low"],
                          control["both_low"]), (17, 16, 15))

    def test_best_fixed_permitted_materials(self):
        key = "cost_minima_all_mixtures_and_penalties"
        self.assertEqual(self.old[key], ["facts/compact"])
        self.assertEqual(set(self.new["facts"][key]),
                         {"procedure/near", "facts/near", "facts/after"})
        self.assertEqual(self.new["awm_rule"][key], ["awm_rule/after"])

    @staticmethod
    def delta(group, target, q, penalty):
        terms = group["self_near_minus"][target]
        a, b = terms["stable"]
        c, d = terms["change_slope"]
        return a+b*penalty+q*(c+d*penalty)

    def test_old_reversals_are_constrained(self):
        for l in (0, 25, 200):
            q = Fraction(2+l, 24+3*l)
            self.assertEqual(self.delta(self.old, "facts/near", q, l), 0)
            self.assertEqual(self.delta(self.old, "facts/compact", q, l), q*(22+2*l))
            self.assertEqual(self.delta(self.old, "procedure/early", q, l), q*(2*l-50))
            self.assertEqual(self.delta(self.old, "procedure/compact", q, l),
                             -2-l+q*(2*l-62))

    def test_new_comparison_depends_on_position(self):
        for q, l in product((0, Fraction(5, 7), 1), (0, 2, 20)):
            self.assertEqual(self.delta(self.new["facts"], "facts/near", q, l), 0)
            self.assertEqual(self.delta(self.new["awm_rule"], "awm_rule/after", q, l), 12*q)
            self.assertEqual(self.delta(self.new["awm_rule"], "awm_rule/near", q, l),
                             (q-1)*(10+l)+q*(4-2*l))


if __name__ == "__main__":
    unittest.main()
