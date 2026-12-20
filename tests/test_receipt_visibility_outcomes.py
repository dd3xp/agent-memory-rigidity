from itertools import product
from unittest import TestCase

from rigidity_benchmark.receipt_conflict_control import OUTCOMES
from rigidity_benchmark.receipt_visibility_outcomes import boundary, examples, paired_routes


class VisibilityOutcomesTest(TestCase):
    def test_all_publication_pairs(self):
        for shown, hidden in product(OUTCOMES, repeat=2):
            row = paired_routes([(shown, hidden)])
            self.assertEqual(row["repeat_net"], (shown == "repeat") - (hidden == "repeat"))
            self.assertEqual(row["delivery_net_by_hiding"], (hidden == "target") - (shown == "target"))
            self.assertEqual(row["transitions"][shown][hidden], 1)
            self.assertEqual(row["two_sided_p"], 1)

    def test_no_decision_and_nonpublication(self):
        self.assertIsNone(paired_routes([])["two_sided_p"])
        self.assertIsNone(paired_routes([])["repeat_rate_difference"])
        self.assertEqual(paired_routes([("absent", "absent")])["ties"], 1)
        for pair in (("unknown", "repeat"), ("target",), None, ("absent", None)):
            with self.assertRaises(ValueError):
                paired_routes([pair])

    def test_enumerate_swaps_under_the_sharp_null(self):
        for n in range(9):
            totals = [abs(sum(coins)) for coins in product((-1, 1), repeat=n)]
            for k in range(n+1):
                pairs = ([("repeat", "target")]*k + [("target", "repeat")]*(n-k)
                         + [("direct", "absent"), ("repeat", "repeat")])
                r = paired_routes(pairs)
                self.assertEqual(r["ties"], 2)
                self.assertEqual(r["two_sided_p"],
                                 sum(t >= abs(2*k-n) for t in totals)/len(totals))
        self.assertIsNone(boundary(5))
        self.assertEqual(boundary(6), 6)
        self.assertEqual(boundary(8), 8)
        self.assertEqual(boundary(32), 23)

    def test_identical_endpoint_can_mask_opposite_delivery_changes(self):
        cases = examples()["cases"]
        self.assertEqual({c["repeat_net"] for c in cases.values()}, {8})
        self.assertEqual({c["two_sided_p"] for c in cases.values()}, {1/128})
        self.assertEqual({k: c["delivery_net_by_hiding"] for k, c in cases.items()},
                         dict(repair=8, trade_errors=0, no_publication=0, direct_and_lose=-8))
