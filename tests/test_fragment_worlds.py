import unittest
from fractions import Fraction
from itertools import product

from research.paper.fragment_worlds import (
    DESIGNS, MASKS, Design, World, balance, combine, flags, groups, profile, supports,
)


class FragmentTests(unittest.TestCase):
    def test_opposite_goals_need_inversion(self):
        for q, probes, target in product(range(4), repeat=3):
            w = World(0, q, probes, target)
            self.assertEqual(combine(q, w.cards(3)), target)
            for side, observed, action in w.cards(3):
                self.assertEqual(observed, int(bool(probes & side)))
                if bool(q & side) == bool(probes & side):
                    self.assertEqual(action, int(bool(target & side)))
                else:
                    self.assertNotEqual(action, int(bool(target & side)))

    def test_two_distinct_cards_required(self):
        w = World(3, 1, 2, 0)
        for cards in ((), w.cards(1), w.cards(2)*2, w.cards(3)[::-1]):
            with self.assertRaises(ValueError):
                combine(1, cards)

    def test_reject_bad_weights_or_symbols(self):
        for counts in ((0, 0, 0, 0), (1, 1, 1), (0, -1, 2, 4)):
            with self.assertRaises(ValueError):
                Design("invalid", counts)
        with self.assertRaises(ValueError):
            World(0, 0, 4, 2)
        with self.assertRaises(ValueError):
            Design("invalid", cue="typo")

    def test_every_hidden_side_has_a_witness_at_fixed_probe(self):
        base = Design("base")
        for w, _ in base.worlds():
            for side in (1, 2):
                other = World(w.old, w.request, w.probes, w.target ^ side)
                self.assertEqual(base.view(w, 3-side), base.view(other, 3-side))
                self.assertNotEqual(base.view(w, 3), base.view(other, 3))

    def test_no_hint_does_not_identify_target(self):
        base = Design("base")
        for mask in MASKS.values():
            cells = groups(base, mask)
            self.assertEqual(sum(sum(v.values()) for v in cells.values()), 256)
            self.assertTrue(all(len(c) == 4 >> mask.bit_count() for c in cells.values()))

    def test_closed_form_upper_bounds(self):
        # Independent check. Knowing one binding splits the 2x2 table by row or column.
        for row in supports() + balance():
            a, b, c, d = (row[k] for k in ("neither", "west", "east", "both"))
            total = a+b+c+d
            best = (max(a, b, c, d), max(a, b)+max(c, d), max(a, c)+max(b, d), total)
            for key, numerator in zip(MASKS, best, strict=True):
                self.assertEqual(Fraction(row[key + "_best"]), Fraction(numerator, total))
            self.assertEqual(row["necessary"], int(min(a, b, c, d) > 0))
            self.assertEqual(row["balanced"], int(a == b == c == d))

    def test_only_one_support_and_three_equal_weight_vectors(self):
        self.assertEqual(len(supports()), 15)
        self.assertEqual(sum(r["necessary"] for r in supports()), 1)
        self.assertEqual(len(balance()), 81)
        self.assertEqual(sum(r["balanced"] for r in balance()), 3)

    def test_history_can_change_the_information_bound(self):
        for visible, expected in ((False, "1/2"), (True, "1")):
            rows = profile(Design("one", (0, 1, 1, 0), recipe=visible))
            for side in ("east", "west"):
                self.assertEqual(rows[side]["optimum"], expected)

    def test_guessing_and_certainty_differ(self):
        rows = profile(Design("half", (3, 1, 1, 1)))
        self.assertEqual(flags(rows), (True, False))
        self.assertEqual(rows["east"]["resolved"], "0")
        self.assertEqual(rows["east"]["optimum"], "2/3")

    def test_one_sided_id_leak(self):
        rows = profile(Design("id", cue="writer"))
        self.assertEqual(rows["west"]["resolved"], "1")
        self.assertEqual(rows["east"]["resolved"], "0")

    def test_complete_old_mapping_leaks_both_sides(self):
        for cue in ("reference", "which", "old_view", "joint"):
            self.assertEqual(profile(Design("test", cue=cue))["none"]["resolved"], "1")

    def test_known_distance_is_enough_with_one_card(self):
        for key in ("east", "west"):
            self.assertEqual(profile(Design("count", cue="count"))[key]["resolved"], "1")

    def test_shared_bijection_beats_two_fragment_requirement(self):
        d = Design("one", mappings="shared")
        self.assertEqual([v["optimum"] for v in profile(d).values()], ["1/2", "1", "1", "1"])

    def test_complete_information_always_suffices(self):
        self.assertEqual(len({d.name for d in DESIGNS}), 17)
        for d in DESIGNS:
            self.assertEqual(profile(d)["both"]["resolved"], "1")
