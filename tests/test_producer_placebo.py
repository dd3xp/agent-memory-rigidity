"""No model calls or historical scores required."""
from unittest import TestCase

from rigidity_benchmark.producer_placebo import compare, score
from rigidity_benchmark.selective_graph import METHODS


class ProducerPlaceboTests(TestCase):
    def test_unchanged_old_method_creates_apparent_switch(self):
        a, b = METHODS[:2]
        result = compare([(a, "old", b)])
        self.assertEqual((result["relative_old_original"], result["relative_old_alternative"]), (0, 1))
        self.assertEqual(result["fixed_old_flips"], 0)

    def test_unchanged_alternative_erases_apparent_switch(self):
        a, b = METHODS[:2]
        self.assertTrue(score(b, "old", a)["relative_old"])
        self.assertFalse(score(b, "old", b)["relative_old"])
        self.assertTrue(score(b, "old", b)["fixed_old"])

    def test_no_submission_and_third_method(self):
        _, b, c = METHODS[:3]
        result = compare([("none", "unsubmitted", b), (c, "correct", b)])
        self.assertEqual((result["n"], result["submitted"]), (2, 1))
        self.assertEqual(result["relative_flips"], 0)
        self.assertEqual(result["fixed_original"], 1)
        self.assertEqual(result["fixed_old_original"], 0)

    def test_all_valid_methods_and_products_are_invariant_at_fixed_reference(self):
        for product in ("old", "correct", "other"):
            for method in METHODS:
                values = [score(method, product, ref) for ref in METHODS]
                self.assertEqual(len({(r["fixed"], r["fixed_old"]) for r in values}), 1)

    def test_refuse_corrupted_encodings(self):
        first, second = METHODS[:2]
        for row in [(first, "old", first), ("none", "correct", second),
                    (second, "unsubmitted", second), (first, "?", second),
                    ("?", "old", second), (first, "old", "?")]:
            with self.assertRaises(ValueError):
                compare([row])
