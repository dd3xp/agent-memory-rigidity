import json
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import openness47_design as design
from rigidity_benchmark import openness47_trial as trial
from rigidity_benchmark.openness47_aggregate import aggregate, conditional_interval
from rigidity_benchmark.price44_request import execute_plan


class AggregateOpenness(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = design.build(dict(seed="6"*64, coins="01"*128))
        with TemporaryDirectory() as tmp:
            cls.report, _ = trial.execute(Path(tmp), cls.plan, trial.scripted, workers=1)

    def test_joint_cost_can_grow_without_an_openness_effect(self):
        summary = aggregate(self.plan, self.report)
        self.assertEqual(summary["primary"]["mean"], 0)
        self.assertIsNone(summary["primary"]["conditional_positive_ci95"])
        for c in summary["cells"]:
            price = c["joint_spending"]
            self.assertEqual(price["regret"]["facts"], 0)
            self.assertEqual(price["other_component"], 0)
            expected = 12 if c["changed"] and c["width"] > 1 else 0
            self.assertEqual(price["mean_difference"], expected)
        for key in ('"slot"', '"note"', '"owner"', '"plan"', '"outcome"', '"scene"'):
            self.assertNotIn(key, json.dumps(summary))

    def test_rescues_are_separate_from_price(self):
        report = deepcopy(self.report)
        for x in report["rows"]:
            if x["width"] == 16 and x["changed"] and x["arm"] == "facts":
                job = design.task(self.plan["schedule"][x["owner"]-1], item=x)
                x["outcome"] = execute_plan(job, None, "blocked")
        result = aggregate(self.plan, report)
        cell = next(c for c in result["cells"] if c["width"] == 16 and c["changed"])
        self.assertEqual(cell["delivery"]["procedure_only"], 32)
        self.assertEqual(cell["old_choice"]["net"], 32)
        self.assertIsNone(cell["joint_spending"]["mean_difference"])
        self.assertEqual(result["primary"]["histories"], 32)

    def test_equal_price_shift_and_interaction(self):
        report = deepcopy(self.report)
        for x in report["rows"]:
            if x["width"] == 2 and x["changed"] and x["arm"] == "procedure":
                job = design.task(self.plan["schedule"][x["owner"]-1], item=x)
                bits = design.display(design.B, self.plan["schedule"][x["owner"]-1]["names"])
                x["outcome"] = execute_plan(job, bits, "submitted")
        result = aggregate(self.plan, report)
        self.assertEqual(result["primary"]["mean"], 1)
        self.assertEqual(result["descriptive"]["tariff_interaction"], 1)

    def test_reject_partial_and_separate_no_admissions(self):
        report = deepcopy(self.report)
        report["rows"].pop()
        with self.assertRaises(ValueError):
            aggregate(self.plan, report)
        for x, h in zip(report["enrollment"], report["histories"], strict=True):
            x["admitted"], h["note"] = False, None
        report["rows"] = []
        result = aggregate(self.plan, report)
        self.assertIsNone(result["primary"]["p"])
        self.assertIsNone(result["descriptive"]["tariff_interaction"])
        self.assertEqual(result["enrollment"]["matched_pairs"], 0)

    def test_direction_not_magnitude(self):
        self.assertIsNone(conditional_interval(0, 0))
        self.assertAlmostEqual(conditional_interval(6, 0)[0], .025**(1/6))
        self.assertAlmostEqual(conditional_interval(0, 6)[1], 1-.025**(1/6))
        lower, upper = conditional_interval(11, 11)
        self.assertAlmostEqual(lower+upper, 1)
        self.assertLess(lower, .5)
