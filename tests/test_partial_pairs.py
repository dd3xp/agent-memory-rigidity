from fractions import Fraction
from itertools import product
from unittest import TestCase

from research.paper.partial_pairs import bounds, discordances, tabulate, tail


class MissingPairs(TestCase):
    def test_single_arm_cases_against_binary_completion(self):
        for groups in product(("old", "other", "unobserved"), repeat=4):
            grid = tabulate([groups[:2], groups[2:]])
            truth = set()
            for vals in product((0, 1), repeat=4):
                if any(a != "unobserved" and int(a == "old") != b
                       for a, b in zip(groups, vals, strict=True)):
                    continue
                first, second = vals[0]-vals[1], vals[2]-vals[3]
                truth.add(((first, second).count(1), (first, second).count(-1)))
            self.assertEqual(discordances(grid), truth)
            self.assertEqual(bounds(grid, 2)["unobserved"], groups.count("unobserved"))

    def test_early_stop_cannot_be_scored_as_ties_or_failures(self):
        grid = tabulate([("old", "other")]*6 + [("unobserved", "unobserved")])
        result = bounds(grid, 7)
        self.assertFalse(result["full_table_observed"])
        self.assertEqual(result["complete"], 6)
        self.assertEqual(result["net_counts"], [5, 6, 7])
        self.assertEqual(result["possible_complete_table_tails"], ["1/64", "1/8"])
        self.assertEqual(result["fraction_limits"], ["5/7", "1"])
        with self.assertRaises(ValueError):
            bounds(grid, 6)

    def test_ties_and_returned_rejections_are_observed(self):
        grid = tabulate([("old", "other")]*8 + [("other", "other")]*9 + [("old", "old")])
        result = bounds(grid, 18)
        self.assertTrue(result["full_table_observed"])
        self.assertEqual(result["net_counts"], [8])
        self.assertEqual(result["possible_complete_table_tails"], ["1/128", "1/128"])
        self.assertEqual(result["fraction_limits"], ["4/9", "4/9"])

    def test_complete_tails_by_relabelling_every_discordance(self):
        for n in range(10):
            for plus in range(n+1):
                count = sum(abs(sum(b)) >= abs(n-2*plus) for b in product((-1, 1), repeat=n))
                self.assertEqual(tail(plus, n-plus), Fraction(count, 2**n))

    def test_exactly_one_side_and_input_contract(self):
        grid = tabulate([("old", "unobserved"), ("unobserved", "other")])
        self.assertEqual(bounds(grid, 2)["net_counts"], [0, 1, 2])
        with self.assertRaises(ValueError):
            bounds(tabulate([]), 0)
        with self.assertRaises(ValueError):
            tabulate([("missing", "old")])
        with self.assertRaises(ValueError):
            discordances({})
        grid["other"]["old"] = -1
        with self.assertRaises(ValueError):
            bounds(grid, 1)
