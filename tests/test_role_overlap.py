import csv
import io
import unittest
from itertools import product

from research.paper.role_overlap import Exposure, OUTPUT, profile, summarize, table


def group(h=0, w=1, *, help_result=True, stale_result=False, old=True, off_help=False):
    return [Exposure(h, w, True, off_help, help_result, help_result),
            Exposure(h, w, False, True, stale_result, old),
            Exposure(h, w, False, False, False, False)]


class RoleOverlap(unittest.TestCase):
    def test_joint_event(self):
        actual = profile(group())
        self.assertTrue(actual["strict"])
        self.assertTrue(actual["old_loss"])

    def test_unrelated_loss_is_not_directional(self):
        actual = profile(group(old=False))
        self.assertTrue(actual["sign_flip"])
        self.assertFalse(actual["old_loss"])
        self.assertFalse(actual["strict"])

    def test_unreachable_not_negative(self):
        r = summarize(group(off_help=True), False)
        self.assertEqual((r["eligible"], r["min_both"], r["max_both"]), (0, "", ""))
        self.assertEqual(r["old_loss"], 1)

    def test_history_does_not_imply_common_width(self):
        events = group(w=1, help_result=False) + group(w=2, stale_result=True, old=False)
        self.assertEqual(summarize(events, False)["both"], 1)
        self.assertEqual(summarize(events, True)["both"], 0)

    def test_do_not_join_different_writers(self):
        events = group(1, help_result=False) + group(2, stale_result=True, old=False)
        self.assertEqual(summarize(events, False)["both"], 0)

    def test_countervailing_rescue_removes_net_loss(self):
        events = group()
        events[-1] = Exposure(0, 1, False, False, True, False)
        r = summarize(events, True)
        self.assertEqual((r["both"], r["strict"]), (1, 0))

    def test_all_binary_trajectories(self):
        for a, b, c, d, e, f in product((False, True), repeat=6):
            events = [Exposure(0, 1, True, a, b, b),
                      Exposure(0, 1, False, c, d, not d), Exposure(0, 1, False, e, f, not f)]
            r = profile(events)
            self.assertEqual(r["eligible"], not a and (c or e))
            self.assertEqual(r["strict"], b > a and d + f < c + e)

    def test_inconsistent_recipe(self):
        with self.assertRaises(ValueError):
            Exposure(0, 1, False, False, True, True)
        with self.assertRaises(ValueError):
            Exposure(0, 1, True, False, True, False)

    def test_aggregates(self):
        self.assertEqual(OUTPUT.read_bytes(), table().encode())
        data = list(csv.DictReader(io.StringIO(table())))
        self.assertEqual([row["units"] for row in data], ["8", "32", "8", "32"])
        self.assertEqual([row["eligible"] for row in data], ["8", "8", "0", "0"])
        self.assertEqual([row["strict"] for row in data], ["1", "1", "0", "0"])
