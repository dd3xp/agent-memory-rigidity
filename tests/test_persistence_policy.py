"""Controls for a policy that cannot see hidden answers or future performance."""
from unittest import TestCase

from rigidity_benchmark.persistence_policy import crossing, decide


def observed(tag):
    return [{"status": "catalog_inspected", "observed_contract": tag}]


class TestPolicy(TestCase):
    def test_no_access_to_labels_or_outcomes(self):
        history = [{"trace": observed("first")}, {"trace": observed("last")}]
        self.assertTrue(decide(history, observed("last"), "match_observed"))
        self.assertFalse(decide(history, observed("first"), "match_observed"))
        self.assertTrue(decide(history, observed("first"), "inverted"))
        self.assertFalse(decide(history, [], "match_observed"))
        self.assertFalse(decide([{"trace": []}], observed("first"), "match_observed"))
        self.assertFalse(decide([{"trace": []}], observed("first"), "inverted"))
        self.assertTrue(decide([], [], "always_once"))

    def test_mixture_crossing_requires_both_signs(self):
        def cell(a, b, n):
            return dict(n=n, totals={"always_once": {"immediate": a}, "hidden": {"immediate": b}})
        self.assertEqual(crossing(cell(3, 1, 6), cell(0, 2, 3))["denominator"], 3)
        self.assertIsNone(crossing(cell(4, 3, 4), cell(1, 0, 2)))
        self.assertIsNone(crossing(cell(1, 1, 4), cell(0, 1, 2)))
        self.assertIsNone(crossing(cell(1, 0, 4), cell(0, 0, 0)))
