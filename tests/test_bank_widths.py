from itertools import combinations, product
from unittest import TestCase

from rigidity_benchmark.bank_widths import WIDTHS, components, coverage, layout_report, witness
from rigidity_benchmark.common34_design import plan


class LayoutTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary = layout_report(plan())

    def test_connected_does_not_require_direct_comparison_of_every_pair(self):
        self.assertEqual(components([(3, 4), (2, 3), (1, 2), (4, 1)]), [[1, 2, 3, 4]])
        self.assertEqual(components([(1, 4), (2, 3)]*2), [[1, 4], [2, 3]])

    def test_counts_include_all_incomplete_choices(self):
        self.assertEqual(self.summary["layouts_before_width_balance"], 1296)
        self.assertEqual(self.summary["balanced"], 90)
        self.assertEqual(self.summary["connected"], 72)
        self.assertEqual({(x["connected"], x["missing"]): x["layouts"]
                          for x in self.summary["histogram"]},
                         {(False, 0): 6, (False, 4): 12, (True, 2): 48, (True, 4): 24})

    def test_alias_is_exact_and_fails_off_grid(self):
        self.assertEqual(len(self.summary["exact_coverage"]), 6)
        for x in self.summary["exact_coverage"]:
            self.assertEqual(sorted(x["matched_panels"].values()), [0, 0, 0, 0, 2, 2])
            for panel, widths in enumerate(x["layout"], 1):
                for w in WIDTHS:
                    agree = (panel in x["panel_rule"]) == (w in x["width_rule"])
                    self.assertEqual(agree, w in widths)
        with self.assertRaises(ValueError):
            witness([(1, 2), (2, 3), (3, 4), (4, 1)])

    def test_all_one_cell_extensions(self):
        self.assertEqual(self.summary["decisions_per_panel_width"], 24)
        self.assertEqual(self.summary["additional_cell"],
                         dict(decisions=216, distinct_extensions=48, authorized=False))

    def test_minimum_even_if_panel_counts_are_unequal(self):
        # With eight panel-width cells, full coverage forces two panels per width.
        # Check independently by enumerating which two panels receive each width.
        edges = self.summary["panel_target_pairs"]
        n = 0
        for cells in product(combinations(range(4), 2), repeat=4):
            layout = [tuple(i+1 for i, pair in enumerate(cells) if p in pair) for p in range(4)]
            if all(layout) and coverage(edges, layout) == 16:
                self.assertEqual(len(components(layout)), 2)
                n += 1
        self.assertEqual(n, 14)
