import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import crossed48_design as d
from rigidity_benchmark import crossed48_trial as t
from rigidity_benchmark.crossed48_aggregate import aggregate, by_setting
from tests.test_crossed48 import distinguish


def delivered(old, price):
    return dict(old=old, price=price, delivered=True, absent=False,
                optimal=price == 22, regret=price-22)


def abstain():
    return dict(old=False, price=0, delivered=False, absent=True, optimal=False, regret=None)


def task(left, right, facts):
    return dict(left=left, right=right, facts=[facts])


def row(a, b):
    return dict(jobs=[a, b], product=0, disagreements=0, note_squared=0, task_squared=0)


class AggregateTest(unittest.TestCase):
    def test_shared_fact_is_one_observation(self):
        a, b = delivered(True, 34), delivered(False, 22)
        job = task([a, a], [b, b], b)
        s = by_setting([row(job, job)])
        self.assertEqual(s["facts"]["decisions"], 2)
        self.assertEqual(s["workflow"]["decisions"], 8)
        self.assertEqual(s["joint_work_difference_sum"], 48)
        self.assertEqual(s["complete_work_denominator"], 8)
        self.assertEqual(s["complete_work_difference_sum"], 48)

    def test_failed_delivery_is_not_a_free_success(self):
        a, b = delivered(True, 34), delivered(False, 22)
        s = by_setting([row(task([a, a], [a, b], abstain()), task([a, abstain()], [a, b], b))])
        self.assertEqual(s["facts"]["absent"], 1)
        self.assertEqual(s["workflow"]["absent"], 1)
        self.assertEqual(s["jointly_delivered_comparisons"], 3)
        self.assertEqual(s["joint_work_difference_sum"], 24)
        self.assertEqual(s["complete_jobs"], 0)
        self.assertEqual(s["old_denominator"], 8)

    def test_all_distinct_or_identical(self):
        p = d.build("a"*64)
        for adapter in (distinguish, t.scripted):
            with TemporaryDirectory() as tmp:
                report, _ = t.execute(Path(tmp)/"suite", p, adapter, [29]*80)
                s = aggregate(p, report)
            if adapter is distinguish:
                self.assertEqual(s["primary"]["statistic"], 80)
                self.assertEqual(s["sensitivity"]["leave_one_out_range"], [72, 72])
                self.assertEqual(s["distinct"]["repriced_16"]["note_squared_mean"], 1)
            else:
                self.assertIsNone(s["primary"])
                self.assertEqual(s["identical"]["stable_8"]["workflow"]["old"], 80)
                self.assertIsNone(s["distinct"]["stable_8"]["task_squared_mean"])
            self.assertEqual(sum(v["jobs"] for v in s["all_admitted"].values()), 80)
            for private in ("slot", "owner", "allocation", "response_id", "history", "saved_experience"):
                self.assertNotIn(private, json.dumps(s))

    def test_empty_panels_preserve_missing(self):
        s = by_setting([])
        self.assertEqual(s["blocks"], 0)
        self.assertIsNone(s["note_squared_mean"])
        self.assertEqual(s["jointly_delivered_comparisons"], 0)
