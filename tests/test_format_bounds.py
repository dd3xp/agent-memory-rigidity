from itertools import product
import unittest

from research.format_bounds import score_gap


class GrammarBounds(unittest.TestCase):
    def test_exact_over_all_joint_outcomes_in_two_pairs(self):
        allowed = [(False, False), (True, False), (False, True)]
        for a, b, c, d in product(allowed, repeat=4):
            result = score_gap([(a, b), (c, d)])
            possibilities = [range(2) if invalid else [int(win)] for win, invalid in (a, b, c, d)]
            differences = [x-y+z-w for x, y, z, w in product(*possibilities)]
            self.assertEqual((result["low"], result["high"]), (min(differences), max(differences)))
            self.assertLessEqual(result["low"], result["gap"])
            self.assertGreaterEqual(result["high"], result["gap"])

    def test_invalid_is_incompatible_with_delivery(self):
        with self.assertRaises(ValueError):
            score_gap([((False, False), (True, True))])

    def test_handles_ties_and_no_faults(self):
        good, bad = (True, False), (False, False)
        result = score_gap([(good, good), (bad, good)])
        self.assertEqual([result[k] for k in ("gap", "low", "high")], [-1, -1, -1])
