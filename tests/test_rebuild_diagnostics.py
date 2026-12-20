"""Grade masks and the distance to an identical-cost repair."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.incumbent_control import equal_menu
from rigidity_benchmark.rebuild_control import scripted
from rigidity_benchmark.rebuild_design import plan
from rigidity_benchmark.rebuild_diagnostics import absolute, audit, response_pattern, trace
from rigidity_benchmark.rebuild_state import EmptyGraph
from rigidity_benchmark.rebuild_trial import execute
from rigidity_benchmark.selective_graph import EDITS, ORDER


class Diagnostic(unittest.TestCase):
    def setUp(self):
        p = plan()
        g = p["schedule"][0]
        h = p["acquisition"][g["owner"]-1]
        self.old = h["lesson"]["orders"]
        offer = equal_menu(h["menu_seed"], g)
        self.graph = EmptyGraph(offer, self.old, "east")
        w = next(iter(offer))
        self.before = [f"read {w}/0", f"read {w}/1"]
        self.op = offer[w][0]

    def witness(self, commands):
        outcome = self.graph.evaluate("execute", commands)
        return trace(self.graph, commands, outcome)

    def test_order_coding(self):
        self.assertEqual(len({absolute(self.old, e) for e in EDITS}), 4)
        self.assertEqual(absolute(self.old, "east")[1], self.old[1])
        self.assertEqual(absolute(self.old, "west")[0], self.old[0])
        self.assertEqual(absolute(ORDER, "both"), ORDER[::-1])

    def test_boundary_and_overwrite(self):
        for goal, count in (("neither", 1), ("both", 1), ("west", 2), ("east", None)):
            for extra in (0, 14, 15):
                op = " ".join([self.op, *absolute(self.old, goal)])
                row = self.witness(["reset"]*extra + self.before + [op, "publish"])
                self.assertEqual(row["order_arguments_replaced"], count)
                self.assertEqual(row["extra_operation"], 512 if count and extra < 15 else None)
                self.assertEqual(row["accepts"], [goal])

    def test_missing_product(self):
        past = " ".join([self.op, *self.old])
        for steps in (["publish"], self.before + [past, "reset", "publish"],
                      self.before + [past, "read unavailable", "publish"], self.before + [past]):
            row = self.witness(steps)
            self.assertEqual(row["accepts"], [])
            self.assertFalse(row["same_work_fix"])

    def test_classification(self):
        self.assertEqual(response_pattern(dict(neither="neither", east="east", west="west")), "all_correct")
        self.assertEqual(response_pattern(dict(neither="east", east="east", west="east")), "fixed_other")
        self.assertEqual(response_pattern(dict(neither=None, east="east", west="west")), "incomplete")
        self.assertEqual(response_pattern(dict(neither="neither", east="neither", west="west")), "varies")
        with self.assertRaises(ValueError):
            response_pattern(dict(neither="neither", east="east"))

    def test_true_effect_on_synthetic_paths(self):
        p = plan()
        with TemporaryDirectory() as td:
            report, _ = execute(Path(td), p, scripted, workers=4)
        results = audit(p, report["rows"])
        self.assertEqual(results["predicates"], 1152)
        self.assertEqual(results["patterns"]["note"], {"fixed_old": 32})
        self.assertEqual(results["patterns"]["record"], {"all_correct": 32})
        self.assertEqual(results["totals"]["changed_note"]["single"], 64)
        self.assertEqual(results["totals"]["changed_note"]["insert"], 64)
