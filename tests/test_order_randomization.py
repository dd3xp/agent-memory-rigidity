"""Check the v69 blocked reference against direct assignment counting."""
from collections import Counter
from itertools import combinations, permutations, product
import json
from pathlib import Path
import unittest

from research.paper import order_randomization as r


def brute(plus, minus):
    z = [1] * plus + [-1] * minus + [0] * (6 - plus - minus)
    return [sum(v if i in first else -v for i, v in enumerate(z))
            for first in combinations(range(6), 3)]


class Reference(unittest.TestCase):
    def test_every_six_site_block(self):
        for i in range(7):
            for j in range(7 - i):
                self.assertEqual(dict(r.kernel(i, j)), Counter(brute(i, j)))
        with self.assertRaises(ValueError):
            r.kernel(5, 2)

    def test_no_discordance_and_balanced_extremes(self):
        self.assertEqual(r.distribution([(0, 0)] * 6), {0: 64_000_000})
        self.assertEqual(r.distribution([(6, 0)]), {0: 20})
        self.assertEqual(r.distribution([(3, 3)]), {-6: 1, -2: 9, 2: 9, 6: 1})

    def test_combination(self):
        blocks = [(2, 1), (1, 1), (0, 3)]
        exact = Counter(map(sum, product(*(brute(*b) for b in blocks))))
        self.assertEqual(r.distribution(blocks), exact)

    def test_layer_margins_against_three_labeled_discordances(self):
        # In a fixed layer the first three sites in each six-site block
        # get early-first. Place two wins and one loss at all possible sites.
        expected = set()
        for u, v, loss in permutations(range(18), 3):
            positive = [0, 0, 0]
            negative = [0, 0, 0]
            positions = [u, v, loss]
            for j, p in enumerate(positions):
                outcome = positive if (j < 2) == (p % 6 < 3) else negative
                outcome[p // 6] += 1
            first = (int(u % 6 < 3) + int(v % 6 < 3), int(loss % 6 < 3))
            expected.add((first, tuple(sorted(zip(positive, negative, strict=True)))))
        actual = {(first, blocks) for first, opts in r.layer_options(2, 1).items()
                  for blocks in opts}
        self.assertEqual(actual, expected)

    def test_inconsistent_dispatch(self):
        with self.assertRaises(ValueError):
            r.tail_range([r.layer_options(5, 0), r.layer_options(4, 1)], 8, (6, 2))

    def test_all_public_bounds(self):
        actual = r.calculate()
        self.assertEqual(actual, json.loads(Path(r.__file__).with_name(
            "order-randomization.json").read_bytes()))
        self.assertEqual(actual["primary_sign_test"], [22, 1024])
        intervals = actual["conditional_on_third_slot"]
        for tag in ("including_order_margins", "ignoring_order_margins"):
            self.assertEqual(intervals[tag]["extreme"], [128000, 2240000])
            self.assertEqual(intervals[tag]["total"], 64000000)
        self.assertEqual(intervals["upper_count_discordances_only"], 2240000)
