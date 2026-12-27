"""Finite inspection control without any model data."""

from fractions import Fraction
from itertools import combinations
from math import comb
from unittest import TestCase

from rigidity_benchmark import schedule_lookup_value as v
from rigidity_benchmark.schedule_offers import LOOKUP, Market


class CheckValue(TestCase):
    def test_threshold_by_exact_subset_count(self):
        table = v.audit()
        self.assertEqual(table["values_verified"], 2080)
        self.assertEqual([r["cheaper_threshold"] for r in table["strata"]], [14, 5, 54, 19, 107, 37])
        for row in table["strata"]:
            self.assertEqual(row["full_access_gap"], [2, 1])
            self.assertEqual(Fraction(*row["cost_of_always_direct"])-Fraction(*row["cost_of_always_lookup"]),
                             Fraction(*row["old_minus_lookup"]))

    def test_enumerate_small_draws_including_fallback(self):
        for env in [Market(40, 8, False), Market(40, 2, True), Market(40, 8, True)]:
            for count in [1, 2, 3, 39, 40]:
                total = sum(min(env.old, min(draw))+LOOKUP for draw in combinations(env.alternatives, count))
                expected = env.old-Fraction(total, comb(40, count))
                self.assertEqual(v.visit_value(env, count), expected)
                self.assertEqual(v.mean_cost_by_tiers(env, count), env.old-expected)

    def test_equal_fraction_is_not_equal_value(self):
        small = Market(40, 2, True)
        large = Market(160, 8, True)
        self.assertEqual(small.low_count*large.width, large.low_count*small.width)
        for h in range(14, 19):
            self.assertGreater(v.visit_value(small, h), 0)
            self.assertLess(v.visit_value(large, h), 0)
        self.assertEqual(v.visit_value(large, 160), v.visit_value(small, 40))

    def test_stable_and_impossible_queries(self):
        self.assertIsNone(v.switch(Market(160, 2, False)))
        for h in [False, 0, 41, 5.0]:
            with self.assertRaises(ValueError):
                v.visit_value(Market(40, 2, True), h)
        with self.assertRaises(ValueError):
            v.mean_cost_by_tiers(Market(0, 0, True), 1)
