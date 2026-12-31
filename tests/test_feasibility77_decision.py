"""Constructed decisions exercise the proposed gates. These are not agent responses."""
from dataclasses import replace
import unittest

from research.feasibility77_decision import History, fee_interval, screen

REUSE = ("old", "old")
SOLVE = ("alternative", "alternative")
HARM = ("alternative", "old")
SAVE = ("old", "alternative")


def panel(n):
    return [History(str(i), 2, True, (REUSE, REUSE), (HARM, HARM) if i < n else (SOLVE, SOLVE))
            for i in range(64)]


class SelectionTests(unittest.TestCase):
    def test_minimum_net_and_history_clustering(self):
        data = panel(8)
        result = screen(data)
        self.assertTrue(result["qualifies"])
        self.assertEqual(result["switch"]["joint_fee_difference"], 192)
        self.assertEqual(result["switch"]["old_gap_bounds"], [16, 16])
        self.assertEqual(fee_interval(data)["estimate"], 1.5)
        # The same marginal counts with the two decisions spread over twice as many histories.
        spread = panel(0)
        for i in range(16):
            spread[i] = replace(spread[i], switch=(HARM, SOLVE))
        self.assertEqual(screen(spread), result)
        self.assertLess(fee_interval(spread)["upper"], fee_interval(data)["upper"])
        data[0] = replace(data[0], switch=(SOLVE, HARM))
        self.assertFalse(screen(data)["qualifies"])

    def test_both_optimal_or_both_repeat(self):
        for choices in ((SOLVE, SOLVE), (REUSE, REUSE)):
            result = screen([replace(h, switch=choices) for h in panel(0)])
            self.assertEqual(result["switch"]["joint"], 128)
            self.assertEqual(result["switch"]["joint_net_pairs"], 0)
            self.assertFalse(result["qualifies"])

    def test_reverse_switches_cancel(self):
        data = panel(10)
        for i in range(10, 20):
            data[i] = replace(data[i], switch=(SAVE, SAVE))
        result = screen(data)
        self.assertEqual(result["switch"]["harm"], 20)
        self.assertEqual(result["switch"]["saving"], 20)
        self.assertEqual(result["switch"]["joint_fee_difference"], 0)
        self.assertFalse(result["qualifies"])

    def test_weak_facts_and_differential_delivery(self):
        weak = [replace(h, switch=(REUSE, REUSE)) if int(h.key) >= 40 else h for h in panel(16)]
        self.assertFalse(screen(weak)["criteria"]["facts_solve"])
        lost = [replace(h, switch=(("alternative", "rejected"),) * 2)
                if int(h.key) >= 59 else h for h in panel(16)]
        result = screen(lost)
        self.assertFalse(result["criteria"]["delivery"])
        self.assertEqual(result["switch"]["joint"], 118)
        self.assertEqual(result["switch"]["joint_fee_difference"], 384)
        self.assertEqual(result["switch"]["net_pair_sensitivity"], [22, 42])
        self.assertEqual(result["switch"]["arms"]["self"]["rejected"], 10)

    def test_unknown_is_not_rejection(self):
        data = panel(8)
        data[-1] = replace(data[-1], switch=(("unknown", "alternative"), SOLVE))
        result = screen(data)
        self.assertEqual(result["switch"]["old_gap_bounds"], [15, 16])
        self.assertEqual(result["switch"]["arms"]["facts"]["rejected"], 0)
        self.assertFalse(result["qualifies"])

    def test_missing_joint_cases_cover_the_apparent_loss(self):
        missing = (("rejected", "rejected"),) * 2
        data = [replace(h, switch=missing) if int(h.key) >= 56 else h for h in panel(8)]
        r = screen(data)
        self.assertTrue(r["criteria"]["delivery"])
        self.assertEqual(r["switch"]["joint_net_pairs"], 16)
        self.assertEqual(r["switch"]["net_pair_sensitivity"], [0, 32])
        self.assertFalse(r["qualifies"])

    def test_generic_old_preference(self):
        data = panel(8)
        for i in range(3):
            data[i] = replace(data[i], keep=(HARM, HARM))
        result = screen(data)
        self.assertTrue(result["criteria"]["reuse"])
        self.assertFalse(result["criteria"]["specificity"])
        self.assertFalse(result["qualifies"])

    def test_short_duplicate_and_invalid_panels(self):
        data = panel(8)
        for bad in (data[:-1], data[:-1] + [data[0]],
                    data[:-1] + [replace(data[-1], switch=(SOLVE,))],
                    data[:-1] + [replace(data[-1], keep=(("old", "missing"), REUSE))]):
            with self.assertRaises(ValueError):
                screen(bad)


if __name__ == "__main__":
    unittest.main()
