"""No provider. Correct, mistyped and repriced routes through the same workspace graph."""
import unittest

from rigidity_benchmark.fixed_menu_paths import check, check_pair, entries, translate
from rigidity_benchmark.rebuild_state import EmptyGraph
from rigidity_benchmark.selective_graph import EMPTY, METHODS
from rigidity_benchmark.split_release import PAIRS


class FixedMenuPaths(unittest.TestCase):
    def test_complete_support(self):
        result = check()
        self.assertEqual(result["totals"]["edges"], 120*29*35)
        self.assertEqual(result["totals"]["distance_pairs"], 120*29*20)
        for row in result["layouts"]:
            self.assertEqual(row["literal_differences"], 0 if row["width"] == 1 else 120)
            self.assertEqual(sorted(row["optimal_by_method"].values()),
                             {1: [8], 2: [2, 6], 3: [2, 2, 4], 4: [2, 2, 2, 2]}[row["width"]])

    def test_position_dependent_translation(self):
        before = entries((METHODS[0],)*4)
        after = entries(METHODS)
        cmd = " ".join((METHODS[0], *PAIRS[1]))
        for site in before:
            renamed = translate((site, 3, None), cmd, before, after)
            self.assertEqual(renamed.split()[0], after[site][0])
            self.assertEqual(renamed.split()[1:], list(PAIRS[1]))
        self.assertEqual(translate(EMPTY, cmd, before, after), cmd)

    def test_read_price_change_breaks_path_check(self):
        low = entries(METHODS)
        high = dict(low)
        op, cost, role = low["w3"]
        high["w3"] = (op, cost+1, role)
        with self.assertRaises(ValueError):
            check_pair(EmptyGraph(low, PAIRS[2], "east"), EmptyGraph(high, PAIRS[2], "east"))

    def test_change_of_target_breaks_path_check(self):
        menu = entries(METHODS)
        with self.assertRaises(ValueError):
            check_pair(EmptyGraph(menu, PAIRS[0], "west"), EmptyGraph(menu, PAIRS[0], "east"))
