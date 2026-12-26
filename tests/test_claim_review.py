"""Denominators, gates and reported negative evidence."""

from fractions import Fraction
import unittest

from research.paper import claim_review
from research.paper.feedback_opportunities import feedback, weighted


class FeedbackTests(unittest.TestCase):
    def test_equal_history_weighting(self):
        estimate, p = weighted([[1], [-1, 0, 0, 0]])
        self.assertEqual(estimate, Fraction(3, 8))
        self.assertEqual(p, 1)

    def test_opportunity_gates(self):
        for draws in ([], [[]], [[1] * 5], [[2]]):
            with self.assertRaises(ValueError):
                weighted(draws)
        self.assertEqual(weighted([[0], [0, 0]]), (0, 1))
        self.assertEqual(weighted([[-1], [-1], [-1]])[1], Fraction(1, 4))

    def test_no_claim_of_paired_stable_observations(self):
        result = feedback()
        self.assertEqual(result["counts"]["stable"]["eligible"], 0)
        self.assertEqual(sum(result["counts"]["changed"].values()), 64)
        self.assertEqual((result["pairs"], result["histories"]), (28, 16))
        self.assertEqual(result["effect"], Fraction(1, 32))
        self.assertEqual(result["total"]["facts", "exact"], result["total"]["procedure", "exact"])


class CrosswalkTests(unittest.TestCase):
    def test_interrupted_panel_has_no_tail(self):
        for status, tail in (("registered", "1"), ("stopped", "1/16"), ("registered", "")):
            with self.assertRaises(ValueError):
                claim_review.endpoint(45, "test", status, "scene", 18, 16, 16, 6, tail)

    def test_separate_units_and_secondary_test(self):
        table = claim_review.endpoints()
        self.assertEqual(sum(r["core_kit"] for r in table), 9)
        self.assertEqual(len(set(r["version"] for r in table)), 13)
        self.assertEqual([r["two_sided"] for r in table if r["version"] == 35], ["1/4096", "1/16"])
        self.assertEqual([r["version"] for r in table if not r["two_sided"]], [2, 45])
        row = next(r for r in table if r["version"] == 36)
        self.assertEqual((row["included_units"], row["positions"], row["raw_net"]), (32, 64, -1))

    def test_published_projection(self):
        claim_review.check()
