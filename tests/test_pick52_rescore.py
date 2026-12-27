"""Equal scores can mask opposing changes in choice and eligibility."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import pick52_trial as t
from rigidity_benchmark import pick52_design as d
from rigidity_benchmark import pick52_rescore as r


class ContrastTests(unittest.TestCase):
    def test_fixed_choice_crosses_boundary(self):
        l, h = {}, {"k": {"delivered": 1}}
        c = r.split(l, h, "k", "k")
        self.assertEqual(dict(observed=1, rule_twice=2, choice_twice=0), c["delivered"])

    def test_equal_observed_opposing_terms(self):
        l, h = {}, {"k": {"delivered": 1}}
        c = r.split(l, h, "k", None)
        self.assertEqual(dict(observed=0, rule_twice=1, choice_twice=-1), c["delivered"])

    def test_pure_choice(self):
        l = {"k": {"delivered": 1}}
        c = r.split(l, l, None, "k")
        self.assertEqual(dict(observed=1, rule_twice=0, choice_twice=2), c["delivered"])

    def test_switch_symmetry(self):
        l, h = {"f": {"optimal": 1}}, {"g": {"optimal": 1}}
        for a in ("f", "g", None):
            for b in ("f", "g", None):
                x, y = r.split(l, h, a, b)["optimal"], r.split(h, l, b, a)["optimal"]
                self.assertEqual(dict(x), {k: -v for k, v in y.items()})

    def test_reference_geometry(self):
        plan = d.build("a"*64)
        with TemporaryDirectory() as temp:
            report, _ = t.execute(Path(temp)/"x", plan, t.scripted, [1]*60)
        result = r.expand(plan, report)
        self.assertEqual(len(result), 22)
        for row in result:
            for arm in row["totals"].values():
                for values in arm.values():
                    self.assertEqual(values["observed"], 0)
                self.assertEqual(arm["old"]["rule_twice"], 0)
                if row["axis"] == "placement":
                    self.assertEqual(arm["delivered"]["rule_twice"], 0)
