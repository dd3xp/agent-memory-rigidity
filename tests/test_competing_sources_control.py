from itertools import product
from unittest import TestCase

from rigidity_benchmark.competing_sources_control import (
    OPTIONS, assignments, contrast, controls, design, missing_bounds, rotation, swap_test,
)


def scene(i, offered, product_id, name):
    return dict(target=i, incompatible=offered,
                stale=dict(absolute=product_id, obsolete=product_id == offered, slot=name))


class CompetingSourcesTest(TestCase):
    def test_roles_mean_which_side_is_different(self):
        for i in range(4):
            m = assignments(i)
            self.assertEqual(m, dict(none=None, matched=i, east=i ^ 2, west=i ^ 1, both=i ^ 3))

    def test_one_sided_and_equal_failures(self):
        for i in range(4):
            r = assignments(i)
            self.assertEqual(contrast(i, r["east"], None), 1)
            self.assertEqual(contrast(i, r["west"], i), -1)
            self.assertEqual(contrast(i, r["both"], None), 0)
            for output in OPTIONS:
                self.assertEqual(contrast(i, output, output), 0)
            for a, b in product(OPTIONS, repeat=2):
                self.assertEqual(contrast(i, a, b), -contrast(i, b, a))
        self.assertEqual(controls()["equal_output_policies"], 625)

    def test_allocation_coverage_and_cost(self):
        grid = design()
        self.assertEqual(grid["matched_sources"], 8)
        self.assertEqual(grid["potential_learning_calls"]+grid["potential_transfer_calls"], 208)
        self.assertEqual(grid["scenes"], grid["scenes_per_target_width"]*16)

    def test_missing_rival_leaves_zero_in_every_interval(self):
        for i in range(4):
            for k in ("east", "west"):
                a = assignments(i)[k]
                for observed in OPTIONS:
                    z = missing_bounds([scene(i, a, observed, "only")])
                    self.assertLessEqual(z["net_bounds"][0], 0)
                    self.assertGreaterEqual(z["net_bounds"][1], 0)
                    self.assertEqual(z["net_bounds"][1]-z["net_bounds"][0], 2)
        self.assertEqual(missing_bounds([scene(0, 2, 2, "a"), scene(2, 3, None, "b")])["rate_bounds"],
                         [-.25, .75])
        self.assertIsNone(missing_bounds([])["rate_bounds"])

    def test_reject_duplicate_wrong_distance_or_invalid_product(self):
        x = scene(0, 1, 1, "x")
        for batch in [[x, x], [scene(0, 0, 0, "x")], [scene(0, 3, 3, "x")], [scene(1, 0, 9, "x")]]:
            with self.assertRaises(ValueError):
                missing_bounds(batch)
        for k in (False, 4, -1, 0.0):
            with self.assertRaises(ValueError):
                assignments(k)

    def test_weighted_randomization_matches_enumeration(self):
        for values in product(range(-2, 3), repeat=3):
            stats = swap_test(values)
            total = sum(values)
            extreme = sum(abs(sum(x*s for x, s in zip(values, signs))) >= abs(total)
                          for signs in product((-1, 1), repeat=3))
            self.assertEqual(stats, dict(net=total, rate=total/6, two_sided_p=extreme/8))
        self.assertIsNone(swap_test([])["two_sided_p"])
        self.assertEqual(swap_test([0]*32)["two_sided_p"], 1)
        self.assertEqual(swap_test([2]*32)["two_sided_p"], 2**-31)
        with self.assertRaises(ValueError):
            swap_test([3])

    def test_every_panel_has_available_menu_labels(self):
        from rigidity_benchmark.diversity_state import LABELS
        for h, w in product(range(4), range(1, 5)):
            self.assertIn((w, rotation(h, w)), LABELS)
