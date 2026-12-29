"""Test the v48 same-facts reanswer comparison on anonymous cells."""
from itertools import product
import unittest

from research.paper.note_disagreement import calculate, edges, measure, verify_exclusions
from rigidity_benchmark.crossed48_diagnostic import signed


class Counts(unittest.TestCase):
    def test_edges_by_hand_for_all_four_answer_patterns(self):
        for a, b, c, d in product((0, 1), repeat=4):
            expected = ((a != b) + (c != d),
                        sum(x != y for x, y in product((a, b), (c, d))))
            self.assertEqual(edges(a + b, c + d), expected)

    def test_orientation_and_job_label_invariance(self):
        for a, b, c, d in product(range(3), repeat=4):
            raw = measure([(a, b, c, d)])
            for swapped in ((b, a, d, c), (c, d, a, b), (d, c, b, a)):
                self.assertEqual(measure([swapped]), raw)

    def test_denominators_differ_and_gap_can_be_negative(self):
        self.assertEqual(measure([(1, 0, 0, 0)])["gap"], [0, 8])
        self.assertEqual(measure([(1, 1, 1, 1)])["gap"], [-4, 8])
        self.assertEqual(measure([(2, 2, 0, 0)])["gap"], [8, 8])
        self.assertEqual(measure([(0, 0, 0, 0)])["gap"], [0, 8])

    def test_no_empty_or_invalid_exposure_counts(self):
        with self.assertRaises(ValueError):
            measure([])
        for bad in (-1, 3, 1.5):
            with self.assertRaises(ValueError):
                edges(bad, 0)

    def test_reject_ambiguous_cost_exclusion(self):
        empty = (0, 0, 0, 0)
        active = (1, 0, 0, 0)
        # Both widths tie on each block and a non-A cost could fall on
        # either of the complete blocks. One of them has an A.
        rows = [(empty, empty), (active, active), (empty, empty)]
        with self.assertRaises(ValueError):
            verify_exclusions(rows, (0,), signed([0, 4]))

    def test_public_margins(self):
        out = calculate()
        self.assertEqual(out["repriced_workflow_old"], [6, 6])
        panels = out["disagreements"]
        low, high = (panels["all_blocks"][w] for w in ("8", "16"))
        self.assertEqual([low["same_note"], high["same_note"]], [[6, 40], [2, 40]])
        self.assertEqual(low["different_notes"], high["different_notes"])
        self.assertEqual(high["different_notes"], [12, 80])
        self.assertEqual(panels["both_widths_only_endpoints"]["16"]["gap"], [8, 64])
        for name, n in (("without_perfect_contrast", 72),
                        ("endpoints_without_perfect_contrast", 56)):
            for w in ("8", "16"):
                self.assertEqual(panels[name][w]["gap"], [0, n])
