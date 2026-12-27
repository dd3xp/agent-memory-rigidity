from fractions import Fraction
import unittest

from rigidity_benchmark import distant_copy_control as control
from rigidity_benchmark import distant_alternatives as geometry


class ConstantCopy(unittest.TestCase):
    def test_equally_likely_tickets(self):
        for step in range(4):
            stable, changed = (dict(geometry.plans(geometry.build(step, fee, False, False, False)))
                               for fee in (False, True))
            for share in (Fraction(0), Fraction(1, 4), Fraction(2, 3), Fraction(1)):
                row = control.compare(stable, changed, share)
                for label, prices in (("stable", stable), ("changed", changed)):
                    tickets = [geometry.OLD]*(len(prices)*share.numerator)
                    tickets += list(prices)*(share.denominator-share.numerator)
                    costs = [prices[p] for p in tickets]
                    equal = (Fraction(tickets.count(geometry.OLD), len(tickets)),
                             Fraction(costs.count(62), len(tickets)), Fraction(sum(costs), len(tickets)))
                    self.assertEqual(equal, control.expectations(prices, geometry.OLD, share))
                    r = row[label]
                    self.assertEqual(Fraction(r["price_gap"]), share*(6 if label == "changed" else -6))
                    self.assertEqual(Fraction(r["old_component"])+Fraction(r["residual"]),
                                     Fraction(r["price_gap"]))

    def test_wrong_domain(self):
        with self.assertRaises(ValueError):
            control.expectations({"a": 62}, "b", Fraction(1))
        for v in (0.25, Fraction(-1), Fraction(9, 8)):
            with self.assertRaises(ValueError):
                control.expectations({"a": 62}, "a", v)
        with self.assertRaises(ValueError):
            control.compare({"a": 62, "b": 74}, {"a": 74, "b": 62, "c": 66}, Fraction(1, 4))
