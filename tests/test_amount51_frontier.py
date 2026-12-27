from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import amount51_design as d
from rigidity_benchmark import amount51_frontier as frontier
from rigidity_benchmark import amount51_trial as trial


class WorkThresholdTests(unittest.TestCase):
    def test_failure_never_qualifies(self):
        options = [(True, p) for p in frontier.CAPS] + [(False, 0), (False, 62), (False, 100)]
        for a, b in product(options, repeat=2):
            pair = {k: dict(delivered=success, price=price)
                    for k, (success, price) in zip(("procedure", "facts"), (a, b), strict=True)}
            table = frontier.tabulate([pair])
            for r in table:
                p, f = (success and price <= r["cap"] for success, price in (a, b))
                self.assertEqual((r["both"], r["procedure_only"], r["facts_only"], r["neither"]),
                                 (p and f, p and not f, f and not p, not p and not f))

    def test_registered_layouts(self):
        for char in "1234":
            frontier.geometry(d.build(char*64))

    def test_scripted_old_plan(self):
        plan = d.build("7"*64)
        with TemporaryDirectory() as tmp:
            report, _ = trial.execute(Path(tmp)/"suite", plan, trial.scripted, [0, 1]*24)
        scores = trial.summarize(plan, report)
        for group in frontier.curves(plan, report, scores):
            for row in group["counts"]:
                self.assertEqual(row["facts_only"], 12 if group["changed"] and row["cap"] < 74 else 0)
                self.assertEqual(row["both"], 12-row["facts_only"])

    def test_reject_impossible_work(self):
        with self.assertRaises(ValueError):
            frontier.tabulate([])
        with self.assertRaises(ValueError):
            frontier.tabulate([{k: dict(delivered=True, price=63) for k in ("procedure", "facts")}])
