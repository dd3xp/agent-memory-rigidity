from math import comb
import unittest

from rigidity_benchmark.bank35_design import plan
from rigidity_benchmark.bank_pairing_limits import WIDTHS, chance, report


class PairingLimits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = report(plan())

    def test_fixed_cost_and_target_balance(self):
        small, wide = self.data["candidates"]
        self.assertEqual(small["decisions"], 128)
        self.assertEqual(wide["decisions"], 128)
        self.assertEqual(small["balanced_templates"], 4)
        self.assertEqual(wide["balanced_templates"], 90)
        templates = self.data["balanced_split_templates"]
        self.assertEqual(len({str(v) for v in templates}), 90)
        for template in templates:
            self.assertTrue(all(len(set(row)) == 2 for row in template))
            for width in WIDTHS:
                self.assertEqual(sum(width in row for row in template), 2)

    def test_best_case_needs_six_scenes(self):
        self.assertEqual(self.data["minimum_nonzero"], 6)
        for n in (16, 32):
            self.assertAlmostEqual(chance(n, .5, 1), sum(comb(n, k) for k in range(6, n+1))/2**n)
            self.assertEqual(chance(n, 0, 1), 0)
            self.assertEqual(chance(n, 1, 0), 0)
            self.assertLess(chance(n, .25, .9), chance(n, .25, 1))

    def test_wrong_inputs(self):
        for args in ((128, .5, .9), (16, -1, 1), (32, 0, 2)):
            with self.assertRaises(ValueError):
                chance(*args)


if __name__ == "__main__":
    unittest.main()
