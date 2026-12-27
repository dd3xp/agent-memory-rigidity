"""Synthetic cross-check of the self-contained public v58 verifier."""

from copy import deepcopy
from pathlib import Path
from random import Random
import runpy
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import relay58_design as design
from rigidity_benchmark import relay58_score as score
from rigidity_benchmark.relay58_trial import execute, scripted


FOLDER = Path(__file__).resolve().parents[1]/"research"/"benchmark-results"/design.STUDY
verify = runpy.run_path(str(FOLDER/"check_tables.py"))["verify"]


class RelayTables(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = design.build("8"*64)
        with TemporaryDirectory() as path:
            cls.report, _ = execute(Path(path)/"suite", cls.plan, scripted, [0]*40)
        cls.totals = score.summarize(cls.plan, cls.report)

    def test_gate_must_match_cells(self):
        verify(self.totals)
        for field, value in (("numerator", 1), ("block_signs", [1, 0, 1]),
                             ("denominator", 40), ("rising", True)):
            bad = deepcopy(self.totals)
            bad["comparisons"][0]["changed"]["old"][field] = value
            with self.assertRaises(ValueError):
                verify(bad)

    def test_charged_prefix_is_not_choice(self):
        for field, value in (("old", 4), ("assigned", 0), ("work", 16), ("only", 1)):
            bad = deepcopy(self.totals)
            assigned = next(c for c in bad["cells"] if c["entries"] == 1)
            assigned["procedure"][field] = value
            with self.assertRaises(ValueError):
                verify(bad)

    def test_positive_choice_without_paid_loss(self):
        for with_failures in (False, True):
            report = deepcopy(self.report)
            for r in report["rows"]:
                if r["assigned"] or not r["changed"] or r["arm"] != "procedure":
                    continue
                if r["methods"] == 16:
                    relay = min(r["routes"], key=lambda k: len(design.repairs(r, r["routes"][k])))
                    task = dict(action="correct", boxes=design.repairs(r, r["routes"][relay]))
                    r["outcome"] = score.trace(r, dict(action="dispatch", relay=relay), task)
                elif with_failures:
                    r["outcome"] = score.trace(r, r["outcome"]["first"])
            result = score.summarize(self.plan, report)
            verify(result)
            n, k = result["comparisons"]
            self.assertTrue(n["forward"])
            self.assertFalse(k["forward"])
            self.assertEqual(n["changed"]["paid_old"]["numerator"], 0 if with_failures else 8)

    def test_partial_admission_and_mixed_failures(self):
        rng = Random(1729)
        for admitted in ((1, 2), (1, 3), (1, 2, 4), (1, 2, 3, 4)):
            report = deepcopy(self.report)
            for h in report["histories"]:
                if h["owner"] not in admitted:
                    h["note"] = None
            report["enrollment"] = score.enrollment(self.plan, report["histories"])
            report["rows"] = [r for r in report["rows"] if r["owner"] in admitted]
            for r in report["rows"]:
                group = self.plan["schedule"][r["owner"]-1]
                prior = design.repairs(group["practice"][0], group["old"])
                relay = rng.choice(list(r["routes"]))
                true = design.repairs(r, r["routes"][relay])
                correction = rng.choice([prior, true, "AB", "AA", "", None])
                fix = dict(action="correct", boxes=correction) if correction is not None else None
                if r["assigned"]:
                    r["outcome"] = score.assigned_trace(r, fix)
                elif rng.randrange(5):
                    r["outcome"] = score.trace(r, dict(action="dispatch", relay=relay), fix)
                else:
                    r["outcome"] = score.trace(r, None)
            verify(score.summarize(self.plan, report))
