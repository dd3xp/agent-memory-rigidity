"""Synthetic checks for non-identification and valid anonymous bounds."""

from collections import Counter, defaultdict
from itertools import combinations_with_replacement, product
from random import Random
from unittest import TestCase

from research.rollup_context_overlap import ranges, three
from research.rollup_context_public import decode, encode
from research.rollup_context_review import ARMS, LAYOUTS, PRICES
from tests.test_rollup_context_pairs import make
from tests.test_rollup_context_review import synthetic


def aggregate(policy):
    return decode(encode(synthetic(make(policy)), synthetic=True), synthetic=True)


def parity(odd):
    rows = ("111", "100", "010", "001") if odd else ("000", "011", "101", "110")

    def policy(i, price, arm, layout):
        if price == "stable":
            return "old"
        if arm != "procedure":
            return "other"
        flag = rows[i % 4][LAYOUTS.index(layout)]
        return "old" if flag == "1" else "other"
    return aggregate(policy)


class AnonymousOverlap(TestCase):
    def test_exhaust_all_tables_up_to_six_histories(self):
        for n in range(7):
            tables = defaultdict(set)
            for codes in combinations_with_replacement(range(8), n):
                count = Counter(codes)
                key = tuple(sum(v for x, v in count.items() if x & mask == mask)
                            for mask in (4, 2, 1, 6, 5, 3))
                tables[key].add(count[7])
            for key, observed in tables.items():
                lo, hi = three(n, key[:3], key[3:])
                self.assertEqual(set(range(lo, hi + 1)), observed)
        for s, p in (((1, 1, 1), (1, 1, 0)), ((2, 2, 2), (0, 0, 0)), ((True, 0, 0), (0, 0, 0))):
            with self.assertRaises(ValueError):
                three(2, s, p)

    def test_identical_full_release_can_admit_zero_or_eight_repeated_losses(self):
        first, second = parity(True), parity(False)
        self.assertEqual(first, second)
        result = ranges(first, synthetic=True)
        self.assertEqual(result["stable_all_optimal"], (32, 32))
        for profile in result["changed"].values():
            self.assertEqual(set(profile.values()), {(0, 8)})
        with self.assertRaises(ValueError):
            ranges(first, synthetic=False)

    def test_shared_near_histogram_can_rule_out_all_three(self):
        def policy(i, p, a, t):
            if p == "stable":
                return "old"
            if a == "facts":
                return "other"
            # Every layout has 16 procedure-old/demo-other pairs. All 16
            # procedure-old histories at near switch to demo-old at compact.
            if a == "procedure":
                return "old" if i < 16 or t == "compact" else "other"
            return "old" if (t == "compact" and i < 16) else "other"
        bounds = ranges(aggregate(policy), synthetic=True)["changed"]["111"]
        self.assertEqual(bounds["procedure"], (16, 16))
        self.assertEqual(bounds["with_actions"], (0, 0))
        self.assertEqual(bounds["with_both_controls"], (0, 0))

    def test_no_credit_for_either_rejection_or_missing_delivery(self):
        def policy(i, p, a, t):
            if p == "stable":
                return "reject" if i == 0 and t == "compact" else "old"
            if a == "procedure":
                return "old"
            if a == "facts" and t == "early" and i < 4:
                return "missing" if i % 2 else "reject"
            return "other"
        bounds = ranges(aggregate(policy), synthetic=True)["changed"]["111"]
        self.assertEqual(bounds["procedure"], (32, 32))
        self.assertEqual(bounds["with_both_controls"], (28, 28))
        self.assertEqual(bounds["also_stable_optimal"], (27, 28))

    def test_intervals_cover_direct_counts_in_unbalanced_synthetic_panels(self):
        rng = Random("synthetic-overlap")
        for _ in range(5):
            cells = {(i, p, a, l): rng.choice(["old", "other", "reject", "missing"])
                     for i, p, a, l in product(range(32), PRICES, ARMS, LAYOUTS)}
            for i, bits in enumerate(product("01", repeat=3)):
                for j, l in enumerate(LAYOUTS):
                    for arm in ARMS:
                        cells[i, "stable", arm, l] = "old"
                        cells[i, "changed", arm, l] = (
                            "old" if arm == "procedure" and bits[j] == "1" else "other")
            report = ranges(aggregate(lambda *k: cells[k]), synthetic=True)
            stable = {i for i in range(32)
                      if all(cells[i, "stable", a, l] == "old" for a, l in product(ARMS, LAYOUTS))}
            for code, profile in report["changed"].items():
                match = set(range(32))
                for arm, tag in (("procedure", "procedure"), ("awm_rule", "with_actions"),
                                 ("facts", "with_both_controls"), (None, "also_stable_optimal")):
                    expected = ["old" if arm == "procedure" and bit == "1" else "other" for bit in code]
                    if arm:
                        match = {i for i in match if [cells[i, "changed", arm, l] for l in LAYOUTS] == expected}
                    else:
                        match &= stable
                    lo, hi = profile[tag]
                    self.assertLessEqual(lo, len(match))
                    self.assertLessEqual(len(match), hi)
