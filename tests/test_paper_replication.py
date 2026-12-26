"""Exercise only synthetic actions and public group totals."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import csv
import json

from research.paper.rebuild import PRICED, ROOT, replication_counts, replication_table, tariff_counts
from rigidity_benchmark.price44_request import execute_plan
from rigidity_benchmark.price45_analysis import margins
from rigidity_benchmark.price45_design import STUDY, blocks, ledger
from rigidity_benchmark.price45_trial import execute, scripted, summarize
from rigidity_benchmark.rollup43_check import fixture


def views(plan, data):
    rows = margins(summarize(plan, data)["pairs"])
    return [rows[key] for key in ("outcomes", "profile", "joint-choices", "opportunities")]


class GroupedReplication(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = json.loads((ROOT/STUDY/"plan.json").read_bytes())
        with TemporaryDirectory() as tmp:
            cls.report, _ = execute(Path(tmp), cls.plan, scripted)
        cls.rows = views(cls.plan, cls.report)

    def test_totals_and_conditional_test(self):
        stats = replication_counts(*self.rows)
        self.assertEqual(stats["test"]["exact_tail"], "1/131072")
        self.assertEqual(stats["old_vs_cheaper"], 18)
        self.assertTrue(stats["criterion"])
        with (ROOT/PRICED/"outcomes.csv").open(encoding="utf-8") as f:
            table = replication_table(dict(prices=tariff_counts(list(csv.DictReader(f))), replication=stats))
        self.assertEqual(len(table.splitlines()), 2)
        self.assertIn("| Replication | 18 | 18 | 0 | 0 | 1/131072 | 18 | 216 |", table)

    def test_not_delivering_has_no_joint_gap(self):
        data = deepcopy(self.report)
        bank = blocks()
        groups = {g["owner"]: g for g in self.plan["schedule"]}
        for row in data["rows"]:
            if row["arm"] == "off" and row["changed"]:
                g = groups[row["owner"]]
                job = ledger(bank[row["owner"]-1], g, item=row)
                row["outcome"] = execute_plan(job, None, "blocked")
        stats = replication_counts(*views(self.plan, data))
        self.assertEqual(stats["old_vs_failed"], 18)
        self.assertEqual(stats["old_vs_cheaper"], 0)
        self.assertIsNone(stats["joint_price"]["mean"])

    def test_unequal_enrollment(self):
        for n in (0, 4):
            owners = {g["acquisition"][-1] for g in self.plan["schedule"][:n]}

            def admit(req):
                if req.memory and req.slot not in owners:
                    return fixture(req, "save_workflow", dict(workflow=""))
                return scripted(req)

            with TemporaryDirectory() as tmp:
                report, _ = execute(Path(tmp), self.plan, admit)
            stats = replication_counts(*views(self.plan, report))
            self.assertEqual(stats["enrolled"], n)
            if n:
                self.assertEqual(stats["test"]["scenes"], 3*n)
            else:
                self.assertIsNone(stats["test"])
                self.assertIsNone(stats["criterion"])

    def test_cross_file_failures(self):
        for source, row, key in ((0, 2, "off_best"), (1, 1, "both_deliver"), (2, 0, "failure"),
                                 (3, 1, "note_costly_old"), (1, 0, "feasible_plans")):
            rows = deepcopy(self.rows)
            rows[source][row][key] += 1
            with self.assertRaises(ValueError):
                replication_counts(*rows)
        for i in range(4):
            rows = deepcopy(self.rows)
            rows[i].pop()
            with self.assertRaises(ValueError):
                replication_counts(*rows)
