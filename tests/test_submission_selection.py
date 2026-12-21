from itertools import product
from unittest import TestCase

from rigidity_benchmark.competing_score import randomization
from rigidity_benchmark.submission_selection import direction, sensitivity


def brute_force(pairs):
    """Independent enumeration over all unseen directions and all sign assignments."""
    options = [(-1, 0, 1) if v is None else (v,) for pair in pairs for v in pair]
    nets, worst = [], 0
    for values in product(*options):
        scores = [a-b for a, b in zip(values[::2], values[1::2], strict=True)]
        nets.append(sum(scores))
        extreme = sum(abs(sum(x*s for x, s in zip(scores, signs))) >= abs(nets[-1])
                      for signs in product((-1, 1), repeat=len(scores)))
        worst = max(worst, extreme)
    return [min(nets), max(nets)], worst


def original(pairs):
    return randomization((x or 0) - (y or 0) for x, y in pairs)


class Selection(TestCase):
    def test_all_two_scene_projections(self):
        for x in product((-1, 0, 1, None), repeat=4):
            pairs = [x[:2], x[2:]]
            d = sensitivity(pairs, original(pairs))
            self.assertEqual((d["net_bounds"], d["max_extreme"]), brute_force(pairs))
            self.assertEqual(len(d["witness"]), x.count(None))
            self.assertGreaterEqual(d["max_two_sided_p"], d["observed"]["two_sided_p"])

    def test_five_and_six_nonzero_scenes(self):
        for n in [5, 6]:
            pairs = [(1, -1)]*n + [(0, 0)]*(32-n)
            d = sensitivity(pairs, original(pairs))
            self.assertEqual(d["smallest_p_at_observed_magnitudes"], 2**(1-n))
            self.assertEqual(d["max_two_sided_p"], 2**(1-n))
            self.assertEqual(d["robust_forward"], n == 6)
            self.assertFalse(d["robust_reverse"])

    def test_selection_alone_can_be_consistent_with_an_apparent_effect(self):
        pairs = [(1, None)]*8
        d = sensitivity(pairs, original(pairs))
        self.assertTrue(d["observed"]["supports_following"])
        self.assertEqual(d["net_bounds"], [0, 16])
        self.assertEqual(d["max_two_sided_p"], 1)
        self.assertFalse(d["robust_forward"])

    def test_strict_zeros_and_mixed_directions(self):
        for pairs in ([(None, None)]*3, [(0, 0)]*4, [(1, 0), (-1, 1), (None, -1), (0, None)]):
            d = sensitivity(pairs, original(pairs))
            self.assertEqual((d["net_bounds"], d["max_extreme"]), brute_force(pairs))

    def test_direction_lookup_and_unseen_values(self):
        self.assertIsNone(sensitivity([], None))
        for t in range(4):
            self.assertEqual([direction(t, t ^ x) for x in range(4)], [0, 1, -1, 0])
            self.assertIsNone(direction(t, None))
        for v in (-1, 4, True, "0"):
            with self.assertRaises(ValueError):
                direction(1, v)
        for v in (2, True, "0"):
            with self.assertRaises(ValueError):
                sensitivity([(v, 1)], None)
        with self.assertRaises(ValueError):
            sensitivity([(0, 0)], original([(1, 0)]))
