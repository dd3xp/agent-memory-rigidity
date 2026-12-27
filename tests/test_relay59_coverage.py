"""Public-graph controls for geometry and design-based menu coverage."""

from copy import deepcopy
from fractions import Fraction
import json
from pathlib import Path
import runpy
import unittest


FOLDER = Path(__file__).resolve().parents[1]/"research"/"benchmark-results"
tools = runpy.run_path(str(FOLDER/"identification-controls"/"relay-coverage"/"coverage.py"))
plan = json.loads((FOLDER/"release-v59-relay-rival"/"plan.json").read_bytes())


class Coverage(unittest.TestCase):
    def test_draws_are_shared(self):
        audit = tools["audit"](plan)
        self.assertEqual(audit["distinct_draws"], 6)
        self.assertEqual(audit["inclusion"], ["6/7", "20/21", "19/24"])

    def test_substituted_lines_never_count_as_fillers(self):
        for group in plan["schedule"]:
            for row in group["sequence"]:
                g = tools["graph"](group, row)
                for i, name in enumerate(("visible", "hidden")):
                    x = tools["coverage"](g, g["delta"] ^ g[name])
                    self.assertEqual(x[i+1], 1)
                    self.assertEqual(x[0], 0)
                    self.assertEqual(x[3], 0)

    def test_eligible_but_missing_is_not_a_zero_baseline(self):
        group = plan["schedule"][0]
        g = tools["graph"](group, group["sequence"][0])
        missing = next(iter(g["eligible"][4]-g["fillers"]))
        wrong = g["delta"] ^ missing
        self.assertEqual(tools["coverage"](g, wrong), (0, 0, 0, Fraction(20, 21)))
        sizes = [r["total"] for r in tools["matched"](g, wrong)]
        self.assertEqual(sizes, sorted(sizes, reverse=True))
        self.assertGreaterEqual(sizes[-1], 1)

    def test_invalid_pool_or_success_fails_closed(self):
        group = plan["schedule"][1]
        row = deepcopy(group["sequence"][0])
        g = tools["graph"](group, row)
        with self.assertRaises(ValueError):
            tools["coverage"](g, g["correct"])
        row["routes"][row["rival"]] = row["routes"][row["selected"]]
        with self.assertRaises(ValueError):
            tools["graph"](group, row)
