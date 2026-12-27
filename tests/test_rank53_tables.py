"""Offline anonymous-table tests on built-in synthetic choices only."""

from copy import deepcopy
from pathlib import Path
import json
from random import Random
import runpy
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark import rank53_design as design
from rigidity_benchmark import rank53_score as score
from rigidity_benchmark import rank53_tables as tables
from rigidity_benchmark import rank53_trial as trial
from rigidity_benchmark.pick52_trial import fixture
from tests.test_rank53 import replace_workflows


ROOT = Path(__file__).resolve().parents[1]
CHECKER = ROOT/"research"/"benchmark-results"/design.STUDY/"check_tables.py"
verify = runpy.run_path(str(CHECKER))["verify"]


class SummaryTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = design.build("32"*32)
        with TemporaryDirectory() as td:
            cls.example, _ = trial.execute(Path(td)/"suite", cls.plan, trial.scripted, [0, 1]*30)

    def aggregate(self, report):
        result = tables.public_counts(self.plan, report, score.summarize(self.plan, report))
        verify(json.loads(json.dumps(result)))
        return result

    def test_marginals_without_individual_records(self):
        result = self.aggregate(self.example)
        self.assertEqual([r["n"] for r in result["displays"]], [12]*4)
        self.assertEqual([r["n"] for r in result["widths"]], [6]*10)
        self.assertEqual(result["changed"]["numerator"], 0)
        self.assertEqual(result["profiles"][-1]["signed_parts"],
                         dict(region=72, local_items=72, remote_price=0))

        def numbers_only(x):
            if isinstance(x, dict):
                self.assertTrue({"owner", "slot", "choices", "note", "allocation", "cells"}.isdisjoint(x))
                for v in x.values():
                    numbers_only(v)
            elif isinstance(x, list):
                for v in x:
                    numbers_only(v)
            else:
                self.assertIn(type(x), (int, bool, type(None)))
        numbers_only(result)

    def test_positive_signal_negative_slope(self):
        report = deepcopy(self.example)
        replace_workflows(report, lambda p: p["interior"] and p["width"] <= 60)
        result = self.aggregate(report)
        self.assertTrue(result["directional"])
        self.assertEqual(result["changed"]["numerator"], 6)
        self.assertEqual(result["changed"]["slope_difference"], -12)

    def test_unpaired_old_is_not_a_priced_switch(self):
        report = deepcopy(self.example)
        for r in report["rows"]:
            if r["arm"] == "facts" and r["changed"] and r["interior"]:
                r["outcome"] = dict(status="invalid", choices=None, accepted=False, cost=0, error=None)
        result = self.aggregate(report)
        row = result["displays"][-1]
        self.assertEqual(row["procedure"]["old_vs_miss"], 12)
        self.assertIsNone(row["joint_gap"])
        self.assertIsNone(result["profiles"][-1]["signed_parts"])

    def test_partial_acquisition(self):
        for count in (0, 1, 2):
            def partial(req):
                if req.memory and req.slot not in {g["acquisition"][-1] for g in self.plan["schedule"][:count]}:
                    return fixture(req, "save_workflow", {"workflow": ""})
                return trial.scripted(req)
            with TemporaryDirectory() as td:
                report, _ = trial.execute(Path(td)/"suite", self.plan, partial, [0, 1]*30)
            if count < 2:
                with self.assertRaisesRegex(ValueError, "Insufficient"):
                    self.aggregate(report)
            else:
                self.assertEqual(self.aggregate(report)["pairs"], 40)

    def test_graph_choices_failures_and_empty_pairs(self):
        rng = Random(53)
        for _ in range(3):
            report = deepcopy(self.example)
            for r in report["rows"]:
                g = self.plan["schedule"][r["owner"]-1]
                task = design.job(g, r)
                if rng.randrange(2):
                    pick = {k: rng.choice(v) for k, v in task["options"].items()}
                else:
                    eligible = [k for k, (e, _) in design.base.evaluate(design.quote_rows(
                        g, r["changed"], False, design.CUES[r["interior"]])).items()
                                if abs(e) <= task["max_abs_error"]]
                    ids = design.base.encode(g, rng.choice(eligible))
                    pick = {k: next(v for v in row if v[0] == ids[k]) for k, row in task["options"].items()}
                error = sum(item[1] for item in pick.values())
                r["outcome"] = dict(status="submitted", choices={k: v[0] for k, v in pick.items()},
                                    accepted=abs(error) <= task["max_abs_error"], error=error,
                                    cost=sum(v[2] for v in pick.values()))
            self.aggregate(report)

    def test_altered_counts_and_stale_registered_outputs(self):
        real = score.summarize(self.plan, self.example)
        real["directional"] = not real["directional"]
        with self.assertRaises(ValueError):
            tables.public_counts(self.plan, self.example, real)
        data = self.aggregate(self.example)
        for path in (("directional",), ("widths", 0, "n"), ("widths", 1, "facts", "delivered_work"),
                     ("displays", 2, "procedure", "old_vs_cheaper"), ("slopes", 3, "totals", 0),
                     ("profiles", 2, "joint_excess", "procedure", 0), ("changed", "signs", "positive"),
                     ("stable", "transitions", "procedure", "left"), ("changed", "numerator")):
            with self.subTest(path=path):
                changed = deepcopy(data)
                obj = changed
                for k in path[:-1]:
                    obj = obj[k]
                obj[path[-1]] += 1
                with self.assertRaises(ValueError):
                    verify(changed)
