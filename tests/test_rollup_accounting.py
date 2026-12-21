"""Offline examples for decomposition of acceptance and choice differences."""
from itertools import product
import unittest

from rigidity_benchmark.rollup_accounting import ABSENT, bridge, compare, demonstration
from rigidity_benchmark.rollup_geometry import PLANS
from rigidity_benchmark.rollup_tolerance import control


class Accounting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = control()
        cls.cells = cls.data["blocks"][0]["cells"]

    def test_all_transitions_including_explicit_no_submission(self):
        choices = tuple(PLANS) + (ABSENT,)
        for early, late in product(choices, repeat=2):
            row = bridge(["1111000"], ["1111000", "0000101"], early, late)
            self.assertEqual(row["credit_twice"] + row["choice_twice"], 2*row["net"])
            self.assertGreaterEqual(row["credit_twice"], 0)
            if early == late:
                self.assertEqual(row["choice_twice"], 0)
            if early == ABSENT:
                self.assertEqual(row["narrow"] + row["early_under_wide"], 0)

    def test_non_identical_wrong_choices_have_zero_contribution(self):
        row = bridge(["1111000"], ["1111000", "0000101"], "0000000", "1111111")
        self.assertTrue(row["product_changed"])
        self.assertEqual(row["choice_twice"], 0)
        self.assertEqual(row["credit_twice"], 0)

    def test_equal_split_and_offset(self):
        release = bridge(["1111000"], ["1111000", "0000101"], ABSENT, "0000101")
        self.assertEqual((release["credit_twice"], release["choice_twice"]), (1, 1))
        offset = bridge(["1111000"], ["1111000", "0000101"], "1111000", "0000101")
        self.assertEqual((offset["credit_twice"], offset["choice_twice"]), (1, -1))

    def test_unknowns_and_non_nested_outcomes_fail(self):
        for bad in (None, 0, "", "unknown", "unavailable"):
            with self.assertRaises(ValueError):
                bridge(["1111000"], ["1111000"], "1111000", bad)
        with self.assertRaises(ValueError):
            bridge(["1111000"], ["0000101"], "1111000", "0000101")

    def test_reversal_with_no_behavioral_change(self):
        result = demonstration(self.data)
        for entry in result["sum_growing_minus_flat"]:
            self.assertEqual(entry, dict(narrow=0, wide=-2, net=-2, credit_twice=-4, choice_twice=0))
        for j in range(3):
            for name, expected in (("growing", (1, -1)), ("flat", (1, 1))):
                rows = [e["comparisons"][j][name] for e in result["examples"]]
                self.assertEqual(tuple(sum(row["note_minus_off"][k] for row in rows)
                                       for k in ("narrow", "wide")), expected)
                for row in rows:
                    self.assertFalse(row["note"]["product_changed"] or row["off"]["product_changed"])

    def test_reject_mixed_or_incomplete_cells(self):
        for cells in (self.cells*2, self.cells[:2]):
            with self.assertRaises(ValueError):
                compare(cells, 22, 1, 4, {})
        with self.assertRaises(ValueError):
            compare(self.cells, 22, 3, 3, {})

    def test_all_goals_and_contrasts(self):
        for block in self.data["blocks"]:
            for target in (20, 22, 33, 31):
                outcomes = dict(growing=dict(note=("1110000", "1111000"), off=(ABSENT, "0000101")),
                                flat=dict(note=("0001111", "0000111"), off=(ABSENT, ABSENT)))
                result = compare(block["cells"], target, 1, 4, outcomes)
                a = result["growing_minus_flat"]
                self.assertEqual(2*a["net"], a["credit_twice"]+a["choice_twice"])
                self.assertEqual(result["flat"]["note_minus_off"]["credit_twice"], 0)
