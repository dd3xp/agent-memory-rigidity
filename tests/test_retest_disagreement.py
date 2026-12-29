"""Check each binary rectangle and aggregation over the public v64/v65 margins."""
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from itertools import product
import json
from pathlib import Path
import unittest

from research.paper import retest_disagreement as rd


class RetestDisagreementTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data, cls.transitions = rd.load_reports()
        cls.tables, cls.eligibility = rd.common_support(cls.data, cls.transitions)
        cls.report = rd.calculate()

    def test_all_binary_squares(self):
        for a, b, c, d in product(range(2), repeat=4):
            x = rd.compare(Counter({(a, b, c, d): 1}))
            self.assertEqual(x["cross"]-x["within"], 2*(a-b)*(c-d))
            choices = [i-j for i in (a, c) for j in (b, d)]
            self.assertEqual(x["net_left_excess_under_arbitrary_answer_selection"],
                             [min(choices), max(choices)])

    def test_opposite_signs_are_subtracted(self):
        x = rd.compare(Counter({(1, 0, 0, 1): 2, (0, 1, 0, 1): 1, (1, 1, 1, 0): 1}))
        self.assertEqual((x["persistently_right_only"], x["reversed"]), (1, 2))
        self.assertEqual(x["rate_difference"], "-1/4")
        self.assertEqual(x["net_left_excess_under_arbitrary_answer_selection"], [-3, 2])

    def test_common_support_and_matched_margins(self):
        self.assertEqual(self.eligibility, {rd.FACTS: 30, rd.RULE: 29})
        for pair, table in self.tables.items():
            self.assertEqual(table.total(), 27)
            expanded = rd.all_low_endpoint(table, pair, self.data)
            self.assertEqual(expanded.total(), 32)
            for i, name in enumerate(pair):
                grid = self.data["choices"][name]["repriced"]["table"]
                expected = Counter()
                for j, k in product(range(3), repeat=2):
                    expected[j != 1, k != 1] += grid[j][k]
                actual = Counter()
                for row, n in expanded.items():
                    actual[row[i], row[i+2]] += n
                self.assertEqual(actual, expected)

    def test_must_reject_ambiguous_exclusions(self):
        transitions = deepcopy(self.transitions)
        transitions["awm_rule_vs_facts"]["comparable_both"] += 1
        with self.assertRaises(ValueError):
            rd.common_support(self.data, transitions)

    def test_common_comparisons_and_costs(self):
        expected = [(6, 16, 5, 0, [60, 132]), (5, 17, 6, 0, [72, 132]), (1, 1, 0, 0, [-12, 0])]
        for pair, (same, cross, high, other, prices) in zip(rd.CONTRASTS, expected, strict=True):
            x = self.report["contrasts"][rd.comparison(*pair)]["common_expensive"]
            self.assertEqual((x["within"], x["cross"], x["reversed"]), (same, cross, 0))
            self.assertEqual(x["comparison_slots"], 54)
            self.assertEqual(x["persistently_left_only"], high)
            self.assertEqual(x["persistently_right_only"], other)
            self.assertEqual(x["net_fee_under_arbitrary_answer_selection"], prices)
            self.assertEqual(Fraction(x["rate_difference"]), Fraction(high-other, 27))

    def test_missed_deliveries_count_only_for_the_low_endpoint(self):
        for pair, values in zip(rd.CONTRASTS, [(7, 17, 5, 0), (6, 20, 6, 1), (3, 5, 1, 0)], strict=True):
            x = self.report["contrasts"][rd.comparison(*pair)]["all_without_low_delivery"]
            self.assertEqual(x["histories"], 32)
            self.assertEqual((x["within"], x["cross"], x["persistently_left_only"],
                              x["persistently_right_only"]), values)
            self.assertNotIn("net_fee_under_arbitrary_answer_selection", x)

    def test_snapshot(self):
        expected = json.loads(Path(rd.__file__).with_name("retest-disagreement.json").read_bytes())
        self.assertEqual(self.report, expected)
