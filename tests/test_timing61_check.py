"""Reconcile the original v61 screens on artificial complete and incomplete panels."""

from copy import deepcopy
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import timing61_bill as bill
from rigidity_benchmark import timing61_both as both
from rigidity_benchmark import timing61_check as check
from rigidity_benchmark import timing61_score as score
from rigidity_benchmark import timing61_trial as trial


def summaries(plan, report):
    summary = score.summarize(plan, report)
    prices = bill.aggregate(plan, report, summary)
    repeat = both.aggregate(plan, report, summary, prices)
    return summary, prices, repeat


class CheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = trial.d.build("ad"*32)
        with TemporaryDirectory() as tmp:
            cls.report, _ = trial.execute(Path(tmp)/"cases", cls.plan, trial.scripted, [0, 1]*16)
        cls.sample = summaries(cls.plan, cls.report)

    def test_screen_and_gates(self):
        self.assertEqual(check.verify(*self.sample), dict(
            pairs=32, histories=8, timing_screen=True, cost_screen=True))
        for key in ("timing_screen", "cost_screen"):
            main, prices, repeat = deepcopy(self.sample)
            main[key] = False
            with self.assertRaises(ValueError):
                check.verify(main, prices, repeat)

    def test_bills_and_dropped_denominators(self):
        for arm, key in (("procedure", "forced_paid"), ("facts", "optimum"),
                         ("facts", "completed_cost"), ("pairs", "forward_costlier"),
                         ("pairs", "neither"), ("pairs", "other_observed")):
            main, prices, repeat = deepcopy(self.sample)
            main["cells"]["assigned-10"][arm][key] += 1
            with self.assertRaises(ValueError):
                check.verify(main, prices, repeat)

    def test_incomplete_choices_and_post_choice_loss(self):
        for k in (0, 1, 2):
            report = deepcopy(self.report)
            order = next(x for x in report["rows"] if x["start"] == "free")
            order["outcome"] = score.trace(order, order["outcome"]["steps"][:k])
            verified = check.verify(*summaries(self.plan, report))
            self.assertEqual(verified["timing_screen"], k > 0)
            self.assertFalse(verified["cost_screen"])

    def test_varied_legal_paths(self):
        choices = list(bill.routes())
        fixed = [p for p in choices if p[0] == bill.OLD]
        rng = Random(4279)
        for _ in range(5):
            report = deepcopy(self.report)
            for row in report["rows"]:
                assigned = row["start"] == "assigned"
                moves = rng.choice(fixed if assigned else choices)
                k = rng.randrange(int(assigned), 4) if rng.randrange(3) == 0 else 3
                row["outcome"] = score.trace(row, moves[:k])
            self.assertEqual(check.verify(*summaries(self.plan, report))["pairs"], 32)
