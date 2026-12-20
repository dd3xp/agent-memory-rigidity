"""Protect shared baselines and guard against crediting a preference to note identity."""
from itertools import product
from unittest import TestCase

from rigidity_benchmark.crossed_design import VIEWS
from rigidity_benchmark.crossed_mirrors import aligned, exposure, profiles, same_path


class TestMirrors(TestCase):
    def test_only_one_source_can_have_both_opportunities(self):
        for a, b in product((None, 0, 1, 2, 3), repeat=2):
            x = exposure(0, 1, (a, 0, 1), (b, 1, 0))
            y = exposure(1, 0, (b, 1, 0), (a, 0, 1))
            tally = aligned([x, y])
            self.assertEqual(tally["counts"]["opportunity"], int((a == 0) != (b == 1)))
            self.assertEqual(tally["counts"]["both"], tally["counts"]["opportunity"])
            self.assertEqual(tally["mean_after_position_swaps"], tally["counts"]["both"]/4)

    def test_ignoring_identity_can_trigger_the_raw_pattern(self):
        outcomes = (None, 0, 1, 2, 3)
        triggers = 0
        for a, b, x, y in product(outcomes, repeat=4):
            r = exposure(0, 1, (a, x, x), (b, y, y))
            triggers += int(r["both"])
            self.assertEqual(r["both"], r["swap_matches_of_four"]/4)
        self.assertEqual(triggers, 4)

    def test_swap_reference_agrees_with_direct_enumeration(self):
        for u, v, x, y in product((None, 0, 1, 2, 3), repeat=4):
            cases = [exposure(0, 1, (None, *left), (1, *right))
                     for left, right in product(((u, v), (v, u)), ((x, y), (y, x)))]
            self.assertTrue(all(c["swap_matches_of_four"] == sum(s["both"] for s in cases) for c in cases))

    def test_same_derivation_path_requires_same_work_and_reads(self):
        def publication(i, total=12288):
            return dict(slot=i, submitted="neither", final_method="m", work=total)
        b = ["read w0/0", "read w0/1", "m j k", "publish"]
        data = {1: b, 2: b[:2]+["m k k", "publish"], 3: [b[1], b[0], *b[2:]]}
        self.assertTrue(same_path(data, publication(1), publication(2)))
        self.assertFalse(same_path(data, publication(1), publication(2, 12800)))
        self.assertFalse(same_path(data, publication(1), publication(3)))
        self.assertFalse(same_path(data, publication(1), dict(submitted=None)))

    def test_width_denominator_uses_both_targets_once(self):
        self.assertEqual(VIEWS, ("none", "matched", "stale"))
        rows = [dict(width=w, block=b, target=t,
                     **{v:dict(delivered=v == "matched", obsolete=v == "stale", work=12288) for v in VIEWS})
                for w, b, t in product(range(1, 5), range(8), range(2))]
        r = profiles(rows)
        for width in r.values():
            self.assertEqual(width["all"]["stable_gain"], 16)
            self.assertEqual(width["all"]["changed_gain"], 0)
            self.assertEqual(width["all"]["none_work"], 16*13056)
            self.assertEqual(width["omit"]["0"]["old_delta"], 14)
        with self.assertRaises(ValueError):
            profiles(rows[1:])
