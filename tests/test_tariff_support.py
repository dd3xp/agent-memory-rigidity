"""Identify which pricing facts survive removing the matched observations."""

from collections import defaultdict
from itertools import product
import unittest

from research.paper.tariff_checks import check as check_margins
from research.paper.tariff_support import check, derive, outcomes, possibilities


class AggregateRoles(unittest.TestCase):
    def test_independent_exhaustion(self):
        # 0 = switched, 1 = repeated, 2 = repeated with a directional consequence.
        for n in range(5):
            exact = defaultdict(set)
            for actions in product(range(3), repeat=2*n):
                a, b = actions[:n], actions[n:]
                key = (n, n-a.count(0), n-b.count(0), a.count(2), b.count(2))
                pairs = list(zip(a, b))
                exact[key].add((sum(i*j > 0 for i, j in pairs), pairs.count((2, 2))))
            for inputs, support in exact.items():
                self.assertEqual(possibilities(*inputs), support)

    def test_invalid_subsets(self):
        for args in ((1, 2, 1, 0, 0), (1, 0, 1, 1, 1), (3, 1, 0, 0, 1)):
            with self.assertRaises(ValueError):
                possibilities(*args)
        with self.assertRaises(ValueError):
            outcomes(1, 3, 0, 3, 3, 1)

    def test_fixing_the_repetition_count_restricts_overlap(self):
        self.assertEqual(possibilities(2, 1, 1, 1, 1), {(0, 0), (1, 1)})
        self.assertEqual(outcomes(2, 1, 2, 1, 2, missing=1), {(1, 1), (2, 1), (2, 2)})

    def test_identified_and_unidentified_counts(self):
        self.assertEqual(derive(), {
            "v44": {(8, 0), (8, 1), (8, 2)},
            "v45": {(5, 0), (6, 0), (7, 0), (8, 0)},
            "v46_from22": {(0, 0)}, "v46_from34": {(7, 0)},
        })
        check()
        self.assertEqual(check_margins(), (24, 12, 96, 294))
