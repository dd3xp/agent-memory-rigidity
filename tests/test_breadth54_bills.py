"""Synthetic validation of matched-tariff arithmetic and omitted completions."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark import breadth54_bills as bills, breadth54_design as d, breadth54_trial as trial


class BillingTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = d.build("73"*32)
        with TemporaryDirectory() as tmp:
            cls.report, _ = trial.execute(Path(tmp)/"suite", cls.plan, trial.scripted, [1, 0]*30)

    def test_fixed_actions_with_repricing_only(self):
        prices = [dict(x=18, y=19), dict(x=18, y=16)]
        result = bills.price_matrix([("x", "y")]*2, prices)
        self.assertEqual(result, [[-1, 2], [-1, 2]])
        self.assertEqual(bills.bridge(result), dict(net=3, twice_repricing=6, twice_selection=0))

    def test_changed_actions_same_prices(self):
        prices = [dict(x=18, y=14)]*2
        matrix = bills.price_matrix([("x", "y"), ("y", "y")], prices)
        self.assertEqual(bills.bridge(matrix), dict(net=-4, twice_selection=-8, twice_repricing=0))

    def test_adding_components_reproduces_the_gap_change(self):
        matrix = [[8, 11], [2, -4]]
        parts = bills.bridge(matrix)
        self.assertEqual(parts["twice_repricing"] + parts["twice_selection"], 2*parts["net"])
        self.assertEqual(parts["net"], -12)

    def test_constant_choices_are_recovered(self):
        rows = bills.matched_bills(self.plan, self.report)
        self.assertEqual(len(rows), 4)
        for row in rows:
            n = row["complete"]
            self.assertEqual(n, row["opportunities"])
            self.assertEqual(row["arms"]["procedure"]["exact_same"], n)
            self.assertEqual(row["price_gaps"], [[4*n*int(row["changed"])]*2]*2)
            self.assertFalse(any(row["decomposition"].values()))

    def test_failure_prevents_own_and_four_way_comparison(self):
        report = deepcopy(self.report)
        for x in report["rows"]:
            if x["arm"] == "facts" and x["width"] > 10 and x["split"]:
                x["outcome"] = dict(status="invalid", choices=None, error=None, accepted=False, cost=0)
        for row in bills.matched_bills(self.plan, report):
            if len(row["widths"]) == 1:
                self.assertEqual(row["complete"], 3)
            else:
                self.assertEqual(row["complete"], 0)
                self.assertEqual(row["arms"]["procedure"]["both_delivered"], 9)
                self.assertEqual(row["arms"]["facts"]["both_delivered"], 0)
                self.assertIsNone(row["price_gaps"])
                self.assertIsNone(row["decomposition"])

    def test_alignment_is_checked_before_comparing_prices(self):
        report = deepcopy(self.report)
        report["rows"][0]["split"] = not report["rows"][0]["split"]
        with self.assertRaises(ValueError):
            bills.matched_bills(self.plan, report)
