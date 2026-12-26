import unittest
from copy import deepcopy
from fractions import Fraction
from itertools import product

from research.paper.side_pairs import collect
from research.paper.side_review import derive, tail


class AggregateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = collect()

    def test_reversals_use_scene_weights(self):
        for weights in ([], [0, 0], [0, 1, 1, 2, 1], [1, 2, 3, 4], [2, 2, 2, 2]):
            totals = [sum(a*b for a, b in zip(s, weights))
                      for s in product((-1, 1), repeat=len(weights))]
            for observed in set(totals):
                prob = Fraction(sum(abs(x) >= abs(observed) for x in totals), len(totals))
                self.assertEqual(tail(weights, observed), str(prob))

    def test_impossible_net_rejected(self):
        with self.assertRaises(ValueError):
            tail([1, 2], 2)

    def test_submitted_pairs_only(self):
        r = derive(self.data)["switches"][1]
        self.assertEqual((r["deterministic_max"], r["deterministic_n"]), (16, 26))
        self.assertEqual((r["worst"], r["best"]), (10, 16))
        self.assertEqual((r["scene_reference"], r["panel_reference"]), ("1/2048", "1/8"))

    def test_boundaries_keep_sign(self):
        rows = derive(self.data)["switches"]
        self.assertEqual([r["net"] for r in rows], [0, 13, 5, 0, -2])

    def test_mutated_margins_rejected(self):
        for name, key, value in (("work", "delivered", -1), ("switches", "same_diff", 30),
                                 ("overlap", "n", 19), ("switches", "joint", 32),
                                 ("deletion", "units", 14), ("records", "positions", 30)):
            edited = deepcopy(self.data)
            edited[name][0][key] = value
            with self.assertRaises(ValueError):
                derive(edited)

    def test_charge_all_attempts(self):
        rows = [r for r in derive(self.data)["work"] if r["study"] == 35]
        self.assertEqual(sum(r["decisions"] for r in rows), 192)
        self.assertEqual(sum(r["delivered"] for r in rows), 151)
        self.assertEqual(sum(r["absent"] for r in rows), 19)
        self.assertEqual(rows[-1]["failed_total"], 768)
