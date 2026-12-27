from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import transfer50_feasibility as diagnostic
from rigidity_benchmark import transfer50_trial as trial
from rigidity_benchmark.distant_request import execute
from rigidity_benchmark.distant49_score import encode


class Feasibility(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = trial.original.build("de"*32)

    def test_membership_is_not_a_new_attempt(self):
        g = self.plan["schedule"][0]
        def table(w):
            specs = trial.original.job(g, dict(width=w, changed=True))
            return specs, trial.original.jobs.options(specs)

        def classify(selection, w):
            job, _ = table(w)
            action = execute(job, encode(selection), "submitted")
            return diagnostic.classify(g, dict(width=w, changed=True, outcome=action))

        a, core = table(4)
        _, wide = table(52)
        extra = next(iter(wide.keys()-core.keys()))
        invalid = next(iter(trial.original.jobs.options(a, False).keys()-wide.keys()))
        self.assertEqual(classify(extra, 4), "valid_only_at_wider_width")
        self.assertEqual(classify(extra, 52), "delivered_added")
        self.assertEqual(classify(invalid, 4), "volume_never_valid")
        self.assertEqual(classify(next(iter(core)), 52), "delivered_core")
        self.assertEqual(classify(set(), 4), "not_three")
        self.assertEqual(classify(set(g["names"][:3]), 52), "triple_wrong_amount")

    def test_complete_fixture(self):
        inputs = trial.fixture(self.plan)
        with TemporaryDirectory() as tmp:
            result, _ = trial.execute(Path(tmp)/"panel", self.plan, trial.scripted, *inputs)
        rows = result["rows"]
        scores = trial.summarize(self.plan, *inputs, rows)
        checks = diagnostic.breakdown(self.plan, rows, scores)
        self.assertEqual([x["delivered_core"] for x in checks["groups"]], [24]*4)
        with self.assertRaises(ValueError):
            diagnostic.breakdown(self.plan, rows[1:]+[rows[1]], scores)
