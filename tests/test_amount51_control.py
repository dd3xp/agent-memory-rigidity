from fractions import Fraction as F
import unittest

from rigidity_benchmark import amount51_control as control


class AmountNullTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.control = control.evaluate(control.d.build("6"*64))

    def test_mass_and_price(self):
        self.assertEqual(self.control["public_variants"], 96)
        for n, panel in self.control["widths"].items():
            self.assertEqual(F(panel["uniform_rows"]["delivery"]), F(int(n), 145))
            self.assertEqual(F(panel["uniform_classes"]["delivery"]), F(4, 40)+F(int(n)-4, 250))
            for values in panel.values():
                self.assertEqual(F(values["both"]), F(values["delivery"])**2)
                self.assertEqual(F(values["mean_work_among_delivered"]), 68)

    def test_sign_reversal_without_copying(self):
        for n, panel in self.control["widths"].items():
            a, b = panel["uniform_rows"], panel["uniform_classes"]
            self.assertEqual(F(b["both"]) > F(a["both"]), int(n) <= 20)
            self.assertEqual(F(b["old_unconditional"]), F(1, 40))
            self.assertEqual(F(a["old_unconditional"]), F(1, 145))
            self.assertEqual(F(a["old_among_delivered"]), F(1, int(n)))
