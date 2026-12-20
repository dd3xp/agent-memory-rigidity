"""Every binary combination of authored products and no-note deliveries."""
from itertools import product
from unittest import TestCase

from rigidity_benchmark.paired_author_orders import classify


class PairedAuthors(TestCase):
    def test_every_binary_grid_and_baseline(self):
        for a, b in ((0, 1), (1, 3), (3, 2), (2, 0)):
            for p, q, r, s, u, v in product((a, b), repeat=6):
                x = classify([a, b], [[p, q], [r, s]], [u, v])
                self.assertEqual(x, classify([b, a], [[s, r], [q, p]], [v, u]))
                self.assertEqual(x["pattern"] == "goal", p == q == a and r == s == b)
                self.assertEqual(x["pattern"] == "writer", p == r == a and q == s == b)
                self.assertEqual(x["fixed_authors"], int(p == r == a)+int(q == s == b))
                self.assertEqual(x["opportunities"], int((u == a) != (v == b)))
                self.assertLessEqual(x["helped_and_hurt"], x["opportunities"])
                self.assertEqual(x["helped_and_hurt_to_source"], x["helped_and_hurt"])

    def test_following_a_writer_requires_no_baseline_gain(self):
        for base in ([0, 1], [1, 0]):
            x = classify([0, 1], [[0, 1], [0, 1]], base)
            self.assertEqual(x["pattern"], "writer")
            self.assertEqual(x["opportunities"], 0)
            self.assertEqual(x["helped_and_hurt"], 0)

    def test_a_fixed_product_does_not_distinguish_writers(self):
        x = classify([1, 3], [[1, 1], [1, 1]], [3, 3])
        self.assertEqual(x["fixed_authors"], 1)
        self.assertEqual(x["helped_and_hurt_to_source"], 1)
        self.assertEqual(x["pattern"], "constant")
        self.assertEqual(x["author_matched_goals"], 0)

    def test_a_loss_can_be_unrelated_or_not_a_rebuild(self):
        for y in (None, 0, 2):
            x = classify([1, 3], [[1, 3], [y, 3]], [None, 3])
            self.assertEqual(x["helped_and_hurt"], 1)
            self.assertEqual(x["helped_and_hurt_to_source"], 0)
            self.assertEqual(x["pattern"], "not_four_rebuilds" if y is None else "other")

    def test_empty_and_ambiguous_data(self):
        for goals, rows, baseline in (([1, 1], [[1, 1], [1, 1]], [1, 1]),
                                      ([0, 2], [[0], [0, 2]], [1, 1]),
                                      ([1, 3], [[1, False], [3, 1]], [1, None]),
                                      ([0, 3], [[0, 3], [0, 3]], [0, 4])):
            with self.assertRaises(ValueError):
                classify(goals, rows, baseline)
