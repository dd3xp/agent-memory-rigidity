"""Independent enumeration and public-data checks for the order label audit."""
from collections import Counter
from fractions import Fraction
from itertools import product
from unittest import TestCase

from rigidity_benchmark.order_labels import (
    BINS, CODES, CONTROLS, ROOT, Contribution, at_net, histograms, split_ok, synthesize, tail,
)
from rigidity_benchmark.runner import load


def brute_p(deltas):
    swaps = (sum(d * s for d, s in zip(deltas, signs))
             for signs in product((-1, 1), repeat=len(deltas)))
    return Fraction(sum(abs(s) >= abs(sum(deltas)) for s in swaps), 2 ** len(deltas))


class PartitionTests(TestCase):
    def test_all_partitions_exactly_once(self):
        def signature(code):
            return tuple(code[i] == code[j] for i in range(4) for j in range(i))

        self.assertEqual({signature(c) for c in CODES},
                         {signature(c) for c in product(range(4), repeat=4)})
        self.assertEqual(Counter(len(set(c)) for c in CODES), {1: 1, 2: 7, 3: 6, 4: 1})

    def test_one_observation_can_hide_universal_conflict(self):
        row = Contribution(1, (1, 2, 3), (0, -1, 1, 0))
        self.assertEqual(row.scores("0100"), {-1})
        self.assertFalse(split_ok(row.conflicts(), "0100"))
        self.assertTrue(split_ok(row.conflicts(), "0120"))
        self.assertEqual(Contribution(2, row.feasible, row.weights).scores("0100"), {0, 1})

    def test_three_way_witness_excludes_every_binary_partition(self):
        row = Contribution(2, (1, 2, 3), (0, -1, 1, 0))
        self.assertEqual(row.scores("0000"), {-1, 0, 1})
        self.assertEqual([c for c in CODES if split_ok(row.conflicts(), c)],
                         ["0012", "0102", "0120", "0123"])

    def test_invalid_realization_fails(self):
        with self.assertRaises(ValueError):
            Contribution(0, (1, 2, 3), (0, -1, 1, 0))


class SwapTests(TestCase):
    def test_all_completions_and_swaps_small_panels(self):
        panels = [
            [(0,)] * 4,
            [(-1, 1), (-2, 2), (0, 2)],
            [BINS, BINS, BINS, BINS],
            [(-2, -1, 0), (-1, 2), (-2, 0), (0, 1), (0,)],
        ]
        for choices in panels:
            exact = {}
            possible = set()
            for deltas in product(*choices):
                key = sum(deltas), sum(abs(d) == 1 for d in deltas), sum(abs(d) == 2 for d in deltas)
                p = brute_p(deltas)
                self.assertEqual(tail(*key), p)
                exact.setdefault(key[0], set()).add(p)
                possible.add((key, tuple(deltas.count(d) for d in BINS)))
            states = histograms(choices)
            self.assertEqual(set(states), {key for key, _ in possible})
            self.assertTrue(set(states.items()) <= possible)
            for net, p_values in exact.items():
                bounded = at_net(states, net, min(p_values))
                self.assertEqual(bounded["distinct_p"], len(p_values))
                self.assertEqual(bounded["low"]["p"], str(min(p_values)))
                self.assertEqual(bounded["high"]["p"], str(max(p_values)))

    def test_same_total_can_hide_pairing(self):
        states = histograms([(1, 2), (0, 1)])
        support = at_net(states, 2, "1")
        self.assertEqual(support["low"]["p"], "1/2")
        self.assertEqual(support["high"]["p"], "1")

    def test_zero_net_counts_ties(self):
        self.assertEqual(tail(0, 2, 3), 1)
        self.assertEqual(tail(0, 0, 0), 1)

    def test_refuse_bad_support_or_unreachable_test(self):
        for bad in ([], [3], [-3, 0]):
            with self.assertRaises(ValueError):
                histograms([bad])
        with self.assertRaises(ValueError):
            at_net(histograms([(1,), (1,)]), 2, "1")


class ReleaseTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = synthesize()
        cls.studies = cls.data["studies"]

    def test_reproduces_release_and_totals(self):
        self.assertEqual(self.data, load(ROOT / CONTROLS / "order-labels/bounds.json"))
        self.assertEqual(sum(e["decisions"] for e in self.studies.values()), 1456)
        self.assertEqual(sum(e["published_rebuilds"] for e in self.studies.values()), 1142)
        self.assertEqual([e["net"] for e in self.studies.values()], [18, 43, 21, -3, 2, 15, 4, 2])
        self.assertEqual(self.studies["30"]["units"], 48)

    def test_shared_codes_and_joint_exception(self):
        for mode in ("realized", "universal"):
            self.assertEqual(self.data["shared"][mode],
                             {"minimum_symbols": 3, "codes": ["0012", "0102", "0120", "0123"]})
            for v, row in self.studies.items():
                for code, record in row["codes"].items():
                    self.assertEqual(record[mode], v == "29" or len(set(code[1:])) == 3)

    def test_decoder_uses_retained_delivery_and_label(self):
        releases = load(ROOT / CONTROLS / "order-fields/evidence.json")["studies"]
        for v, entry in releases.items():
            if v == "29":
                continue  # The joint rule uses work and delivery directly.
            paths = load(ROOT / entry["study"] / "analysis/paths.json")
            for row in entry["witnesses"]:
                delivered = paths[row["slot"]]["delivered"]
                for t in row["feasible"]:
                    label = "0120"[t]
                    decoded = 0 if delivered else {"0": 3, "1": 1, "2": 2}[label]
                    self.assertEqual(decoded, t)

    def test_competing_unit_count_and_three_way_ambiguity(self):
        v28 = self.studies["28"]
        self.assertEqual((v28["units"], v28["denominator"]), (32, 64))
        self.assertEqual(v28["three_distinct_scores"], 24)
        self.assertEqual(v28["conflict_counts"], {"01/10": 24, "01/11": 24, "10/11": 24})

    def test_conditioning_on_net_does_not_restore_all_tests(self):
        self.assertEqual([r["codes"]["0000"]["at_released_net"]["distinct_p"]
                          for r in self.studies.values()], [13, 1, 6, 1, 22, 2, 80, 4])
        v32 = self.studies["32"]
        self.assertEqual((v32["units"], v32["net"], v32["two_sided_p"]), (32, 4, "11/32"))
        self.assertEqual(v32["codes"]["0123"]["at_released_net"]["low"]["histogram"],
                         [0, 3, 22, 7, 0])
