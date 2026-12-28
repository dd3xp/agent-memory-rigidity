"""Compare aggregate-only algebra to enumerating small binary cubes."""

from collections import Counter, defaultdict
from itertools import combinations_with_replacement, product
from unittest import TestCase

from rigidity_benchmark.awm64_width_overlap import compatible, nested, _ranges


def counts(rows):
    counter = Counter(4*a + 2*b + c for a, b, c in rows)
    return tuple(counter[i] for i in range(8))


def margins(rows):
    return tuple(map(sum, zip(*rows)))


def stats(rows):
    n = Counter(map(sum, rows))
    d = Counter(c-a for a, b, c in rows)
    return margins(rows), tuple(n[i] for i in range(4)), (d[-1], d[0], d[1])


CUBE = list(product((0, 1), repeat=3))


class OverlapTests(TestCase):
    def test_all_anonymous_panels_of_four(self):
        grouped = defaultdict(set)
        for rows in combinations_with_replacement(CUBE, 4):
            grouped[stats(rows)].add(counts(rows))
        self.assertEqual(sum(map(len, grouped.values())), 330)
        self.assertTrue(any(len(v) > 1 for v in grouped.values()))
        for key, expected in grouped.items():
            self.assertEqual(compatible(*key), expected)

    def test_all_nested_subsets_with_two_histories(self):
        grouped = defaultdict(set)
        for rows in combinations_with_replacement(CUBE, 2):
            choices = [[x for x in CUBE if all(a <= b for a, b in zip(x, row))]
                       for row in rows]
            for keep in product(*choices):
                grouped[stats(rows), margins(keep)].add(counts(keep))
        for (key, target), expected in grouped.items():
            self.assertEqual(nested(compatible(*key), target), expected)

    def test_equal_margins_can_hide_complete_replacement(self):
        recurring = [(1, 1, 1), (0, 0, 0), (0, 0, 0)]
        distinct = [(1, 0, 0), (0, 1, 0), (0, 0, 1)]
        self.assertEqual(margins(recurring), margins(distinct))
        self.assertEqual(_ranges(compatible(*stats(recurring)))["affected"], [1, 1])
        self.assertEqual(_ranges(compatible(*stats(distinct)))["affected"], [3, 3])

    def test_range_counts_experience_once(self):
        rows = [(1, 1, 1), (1, 0, 1), (0, 1, 0)]
        t = compatible(*stats(rows))
        self.assertEqual(_ranges(t)["any_adjacent_drop"], [2, 2])
        self.assertEqual(_ranges(nested(t, [2, 1, 1]))["low_high"], [1, 1])

    def test_impossible_or_non_integral_totals_rejected(self):
        with self.assertRaises(ValueError):
            compatible([1, 1, 1], [1, 0, 0, 1], [1, 0, 1])
        with self.assertRaises(ValueError):
            compatible([0, True, 0], [0, 1, 0, 0], [0, 1, 0])
        with self.assertRaises(ValueError):
            nested(compatible(*stats([(1, 1, 1)])), [1, 2, 0])
