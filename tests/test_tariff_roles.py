"""Synthetic tests. No private notes, text, actions or service data."""

from dataclasses import replace
from itertools import product
import unittest

from research.paper.tariff_checks import check, cross_check, table
from research.paper.tariff_roles import (
    Choice, Scene, across_prices, align, contrast, margins, supports,
)


def case(changed, exposed, off, *, writer="a", history=0, width=2):
    fees = {"a": 34 if changed else 22, "b": 22 if changed else 34, "c": 24}
    menu = tuple(list(fees.items())[:width])

    def convert(label):
        return Choice(label == writer, dict(menu).get(label)) if label is not None else None

    return Scene((history, writer), "growing", width, changed, writer, menu,
                 convert(exposed), convert(off))


def support(scenes, level="cell", reverse=False, own=True):
    return supports(align(scenes), level, reverse, own)[0]


class SyntheticRoles(unittest.TestCase):
    def test_price_turn_and_rescue(self):
        for off, field in (("z", "rescue_to_premium"), ("b", "saving_to_premium")):
            scenes = [case(True, "a", "b"), case(False, "a", off)]
            s = support(scenes)
            self.assertEqual((s["eligible"], s["both"], s["strict"]), (1, 1, 1))
            self.assertEqual(across_prices(align(scenes))[field], 1)
            self.assertEqual(support(scenes, reverse=True)["both"], 0)

    def test_perfect_off_is_a_ceiling(self):
        scenes = [case(False, "a", "a"), case(True, "a", "b")]
        s = support(scenes)
        self.assertEqual((s["hurt"], s["eligible"], s["both"]), (1, 0, 0))
        self.assertEqual(across_prices(align(scenes))["no_gain_premium"], 1)

    def test_benefit_and_loss_at_different_widths(self):
        scenes = [case(False, "a", "z"), case(True, "b", "b"),
                  case(False, "a", "a", width=3), case(True, "a", "b", width=3)]
        self.assertEqual(support(scenes, "history")["strict"], 1)
        self.assertEqual(support(scenes)["both"], 0)

    def test_opposing_events_can_cancel(self):
        scenes = [case(False, "a", "z"), case(True, "a", "b"),
                  case(False, "c", "a", width=3), case(True, "b", "b", width=3)]
        s = support(scenes, "history")
        self.assertEqual((s["both"], s["strict"]), (1, 0))

    def test_identity_survives_role_exchange(self):
        scenes = [case(False, "a", "z"), case(True, "b", "b"),
                  case(False, "b", "z", writer="b"), case(True, "b", "b", writer="b")]
        self.assertEqual(support(scenes)["hurt"], 0)
        self.assertEqual(across_prices(align(scenes))["both"], 1)
        with self.assertRaises(ValueError):
            align([scenes[0], replace(scenes[3], history=(0, "a"))])
        with self.assertRaises(ValueError):
            align(scenes[:1] + scenes[3:])

    def test_switch_to_another_plan_can_be_the_rescue(self):
        scenes = [case(False, "a", "z", width=1, writer="b"),
                  case(True, "b", "a", width=1, writer="b")]
        self.assertEqual(support(scenes, own=False)["both"], 1)
        s = support(scenes)
        self.assertEqual((s["help_to_old_loss"], s["net_flip"], s["strict"]), (1, 1, 0))
        self.assertEqual(contrast(scenes[1])["joint_gap"], 0)
        self.assertFalse(contrast(scenes[1])["saving"])

    def test_non_old_intermediate_and_tie(self):
        p = contrast(case(True, "c", "b", width=3))
        self.assertEqual((p["premium"], p["old_loss"], p["joint_gap"]), (True, False, 2))
        s = case(True, "a", "b")
        tied = replace(s, menu=(("a", 22), ("b", 22)), exposed=Choice(True, 22))
        self.assertTrue(contrast(tied)["equal"])
        self.assertFalse(contrast(tied)["can_old_lose"])

    def test_off_failures_and_absent_calls_are_separate(self):
        bad = case(True, "z", "z")
        self.assertEqual((contrast(bad)["net"], contrast(bad)["neither"]), (0, True))
        self.assertFalse(contrast(bad)["can_lose"])
        gap = case(True, None, "b")
        self.assertEqual(margins([bad, gap])["off_only"], 1)
        with self.assertRaises(ValueError):
            contrast(gap)

    def test_missing_pair_does_not_restore_headroom(self):
        scenes = [case(False, "a", "a"), case(True, None, None)]
        counts, bounds = supports(align(scenes), "history", False, True)
        self.assertEqual(counts["complete"], 0)
        self.assertEqual(bounds["strict"], (0, 0))
        self.assertEqual(bounds["hurt"], (0, 1))

    def test_exhaustive_completions_match_dynamic_program(self):
        scenes = [case(False, None, "b"), case(True, None, None),
                  case(False, "a", None, width=3), case(True, "b", "b", width=3)]
        # Independent enumeration of submitted identities, including wrong answers.
        complete = [[case(False, x, "b"), case(True, y, z),
                     case(False, "a", t, width=3), scenes[-1]]
                    for x, y, z, t in product("abz", "abz", "abz", "abcz")]
        for reverse, own in product((False, True), repeat=2):
            _, bounds = supports(align(scenes), "history", reverse, own)
            brute = [support(filled, "history", reverse, own) for filled in complete]
            for k, interval in bounds.items():
                values = [row[k] for row in brute]
                self.assertEqual(interval, (min(values), max(values)))

    def test_bad_schedule_or_outcome(self):
        item = case(False, "a", "b")
        with self.assertRaises(ValueError):
            replace(item, exposed=Choice(True, 34))
        with self.assertRaises(ValueError):
            replace(item, off=Choice(False, 12))
        with self.assertRaises(ValueError):
            align([item, item])
        with self.assertRaises(ValueError):
            align([item, replace(item, changed=True, menu=(("a", 22), ("c", 34)))])


class PublicCounts(unittest.TestCase):
    def test_public_consistency(self):
        self.assertEqual(check(), (24, 12, 96, 294))

    def test_relabeling_writers_breaks_the_margins(self):
        c = table("contrasts", "source panel prices")
        x = ("v46_from22", "multiple", "stable")
        y = ("v46_from34", "multiple", "stable")
        c[x], c[y] = c[y], c[x]
        with self.assertRaises(ValueError):
            cross_check(c, table("persistence", "source panel"))

    def test_common_versus_cross_width_roles(self):
        t = table("roles", "source panel unit direction measure")
        h = t["v45", "all", "history", "forward", "own"]
        s = t["v45", "all", "cell", "forward", "own"]
        self.assertEqual((h["strict"], s["strict"]), (1, 0))
        bounds = table("bounds", "source panel unit direction measure metric")
        for unit, lo, hi in (("history", 1, 2), ("cell", 0, 0)):
            self.assertEqual(bounds["v45", "all", unit, "forward", "own", "strict"],
                             {"minimum": lo, "maximum": hi})


if __name__ == "__main__":
    unittest.main()
