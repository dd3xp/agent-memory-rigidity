"""Regression checks for descriptive, writer-level counts."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import openness47_design as d
from rigidity_benchmark import openness47_trial as trial
from rigidity_benchmark.openness47_review import review
from rigidity_benchmark.price44_request import execute_plan


class Review(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = d.build(dict(seed="5"*64, coins="01"*128))
        with TemporaryDirectory() as tmp:
            cls.report, _ = trial.execute(Path(tmp), cls.plan, trial.scripted, workers=1)

    def test_repeated_writers_do_not_inflate_denominators(self):
        result = review(self.plan, self.report)
        self.assertEqual(result["histories"], 32)
        self.assertEqual(result["recurrence"]["procedure"]["reuse_0_1_2_3"], [0, 0, 0, 32])
        self.assertEqual(result["spending"]["joint"], 96)
        self.assertEqual(result["spending"]["difference"], 1152)
        for pair in result["recurrence"]["procedure"]["overlap"]:
            self.assertEqual(pair["both"], 32)

    def test_keep_undelivered_in_reuse_but_not_joint_price(self):
        report = deepcopy(self.report)
        row = next(x for x in report["rows"] if x["width"] == 16 and x["changed"]
                   and x["arm"] == "procedure")
        job = d.task(self.plan["schedule"][row["owner"]-1], item=row)
        row["outcome"] = execute_plan(job, None, "blocked")
        result = review(self.plan, report)
        self.assertEqual(result["recurrence"]["procedure"]["reuse_0_1_2_3"], [0, 0, 1, 31])
        self.assertEqual(result["spending"]["joint"], 95)
        self.assertEqual(result["spending"]["difference"], 1140)
        endpoint = result["recurrence"]["procedure"]["overlap"][1]
        self.assertEqual(endpoint["low_only"], 1)
        self.assertEqual(endpoint["high_only"], 0)
