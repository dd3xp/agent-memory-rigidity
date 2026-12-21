"""Deterministic identification controls without provider access."""
from itertools import permutations
import unittest

from rigidity_benchmark.nested_rollup import (
    AMOUNTS, ANCHORS, VOLUMES, control, eligible, grid, place,
)
from rigidity_benchmark.rollup_geometry import invert, neighbors


class Design(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.verified = control()

    def test_same_inputs_all_widths(self):
        self.assertEqual(self.verified["heldout_checks"], 3072)
        for row in self.verified["width"]:
            self.assertEqual(row["anchors"]["A"]["repairs"], int(row["changed"]))
            self.assertEqual(len(row["solutions"]), row["tolerance"])
            self.assertEqual(row["k"], row["tolerance"])

    def test_same_goal_different_local_geometry(self):
        for row in self.verified["repairs"]:
            a, b = (row["anchors"][name] for name in ("A", "B"))
            self.assertEqual(a["distance"], b["distance"])
            self.assertEqual(a["accepted"], b["accepted"])
            if row["changed"]:
                self.assertEqual((a["repairs"], b["repairs"]), (1, 2))
                self.assertTrue(set(a["one_edit"]).isdisjoint(b["one_edit"]))
                self.assertEqual((a["one_edit_share_among_winners"], b["one_edit_share_among_winners"]),
                                 ("1/3", "2/3") if row["k"] == 3 else ("1/4", "1/2"))

    def test_check_all_identity_permutations(self):
        # Both projections and the one-edit graph commute with any common relabeling.
        a, b = ANCHORS.values()
        x = set(neighbors(a))
        winners = eligible(grid(AMOUNTS, VOLUMES["repairs"]), 22, 3)
        self.assertEqual(len(x & set(winners)), 1)
        for pi in permutations(range(7)):
            def move(p):
                return "".join(p[i] for i in pi)
            current = set(map(move, winners))
            for anchor, r in [(a, 1), (b, 2)]:
                self.assertEqual(len(current & set(neighbors(move(anchor)))), r)
                self.assertEqual(move(invert(anchor)), invert(move(anchor)))
            for p in winners:
                for column, required in ((AMOUNTS, {22}), (VOLUMES["repairs"], set(range(11, 18)))):
                    total = sum(column[i] for bit, i in zip(move(p), pi) if bit == "1")
                    self.assertIn(total, required)

    def test_two_unique_experiences(self):
        self.assertEqual(len(self.verified["histories"]), 4)
        for row in self.verified["histories"]:
            for k in range(1, 5):
                old = grid(row["amounts"], row["volumes"])
                self.assertEqual(eligible(old, 20, k), [row["plan"]])
                self.assertEqual(eligible(old, 33, k), [row["mirror"]])

    def test_reject_drift(self):
        with self.assertRaises(ValueError):
            eligible({}, 20, True)
        with self.assertRaises(ValueError):
            place(AMOUNTS, "0000000")
        with self.assertRaises(ValueError):
            grid(AMOUNTS, AMOUNTS)
        bad = list(AMOUNTS)
        bad[1], bad[-1] = bad[-1], bad[1]
        table = grid(bad, VOLUMES["width"])
        self.assertNotIn("1101010", eligible(table, 22, 1))
