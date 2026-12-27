"""Synthetic validation of the post hoc v57 grouped repair diagnosis."""

from copy import deepcopy
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import relay57_design as d
from rigidity_benchmark import relay57_score as score
from rigidity_benchmark import relay57_trial as trial


SCRIPT = Path(__file__).resolve().parents[1] / "research" / "benchmark-results" / d.STUDY / "repair_diagnostic.py"
checks = runpy.run_path(str(SCRIPT))


class RepairDiagnostics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = d.build("c"*64)
        with TemporaryDirectory() as tmp:
            cls.base, _ = trial.execute(Path(tmp)/"f", cls.plan, trial.scripted, [0]*d.PAIRS)

    def summarize(self, report):
        rows = checks["correction_check"](self.plan, report)
        checks["verify"](rows, score.summarize(self.plan, report))
        return rows

    def test_valid_and_altered_counts(self):
        ok = self.summarize(self.base)
        self.assertEqual(ok[0]["procedure"]["same_transfer"], 12)
        self.assertEqual(ok[1]["facts"]["same_transfer"], 0)
        for name in ("wrong", "missed", "extra", "old_fix", "same_move_wrong", "prior_target_fix"):
            bad = deepcopy(ok)
            bad[0]["facts"][name] += 1
            with self.assertRaises(AssertionError):
                checks["verify"](bad, score.summarize(self.plan, self.base))

    def test_correct_route_and_bad_repair(self):
        report = deepcopy(self.base)
        for r in report["rows"]:
            if r["entries"] != 20 or r["arm"] != "procedure":
                continue
            g = self.plan["schedule"][r["owner"]-1]
            fix = d.repairs(g["practice"][0], g["old"]) if r["changed"] else ""
            r["outcome"] = score.trace(r, r["outcome"]["first"], dict(action="correct", boxes=fix))
        stable, changed = self.summarize(report)
        self.assertEqual(stable["procedure"]["only_missed"], 12)
        self.assertEqual(stable["procedure"]["same_move_other_delivered"], 12)
        self.assertEqual(changed["procedure"]["old_fix"], 12)
        self.assertEqual(changed["procedure"]["prior_target_fix"], 12)
        self.assertEqual(changed["procedure"]["histories_with_error"], 3)

    def test_reject_incomplete_second_action(self):
        report = deepcopy(self.base)
        r = next(r for r in report["rows"] if r["entries"] == 20)
        r["outcome"] = score.trace(r, r["outcome"]["first"])
        with self.assertRaises(AssertionError):
            self.summarize(report)
