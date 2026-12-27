from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import transfer50_switch as check
from rigidity_benchmark import transfer50_trial as trial
from rigidity_benchmark.transfer50_score import summarize


class Switch(unittest.TestCase):
    def test_all_256_price_patterns(self):
        choices = (None, 62, 68, 74)
        for fa, pa, fb, pb in product(choices, repeat=4):
            row = check.breakdown([(fa, pa, fb, pb)])
            joint = None not in (fb, pb)
            old = fa == pa == 62
            self.assertEqual(row["both_old_stable_and_both_delivered_changed"], int(joint and old))
            self.assertEqual(row["changed_price_gap_joint"], pb-fb if joint else 0)
            groups = row["changed_old_disagreements"]
            for our, alt, side in ((pb, fb, "procedure_only"), (fb, pb, "facts_only")):
                only = our == 74 and alt != 74
                self.assertEqual(groups["alternative_failed"][side],
                                 dict(n=int(only and alt is None), excess=None, alternative_optimal=None))
                for key, common in (("common_origin", True), ("other_joint", False)):
                    hit = only and joint and old == common
                    self.assertEqual(groups[key][side], dict(n=int(hit), excess=74-alt if hit else 0,
                                                            alternative_optimal=int(hit and alt == 62)))
        with self.assertRaises(ValueError):
            check.breakdown([(None, 0, 62, 74)])

    def test_cancellation_keeps_both_directions(self):
        row = check.breakdown([(62, 62, 64, 74), (62, 62, 74, 62), (68, 68, 62, 68)])
        self.assertEqual(row["old_gap_changed"], 0)
        group = row["changed_old_disagreements"]["common_origin"]
        self.assertEqual(group["procedure_only"]["excess"], 10)
        self.assertEqual(group["facts_only"]["excess"], 12)
        self.assertEqual(row["gap_without_old_disagreement"], 6)
        self.assertEqual(row["changed_price_gap_joint"], 4)

    def test_synthetic_panel_and_integrity(self):
        plan = trial.original.build("ab"*32)
        inputs = trial.fixture(plan)
        with TemporaryDirectory() as tmp:
            report, _ = trial.execute(Path(tmp)/"data", plan, trial.scripted, *inputs)
        rows = report["rows"]
        scores = summarize(plan, *inputs, rows)
        summary = check.checked_panel(plan, list(reversed(rows)), scores)
        for cell in summary["by_width"]:
            self.assertEqual(cell["changed_price_gap_joint"], 72)
            self.assertEqual(cell["old_gap_changed"], 6)
        for bad in (rows[1:], rows[1:]+[rows[1]]):
            with self.assertRaises(ValueError):
                check.checked_panel(plan, bad, scores)
        broken = deepcopy(scores)
        broken["cells"][1]["paired"]["total"] += 2
        with self.assertRaises(ValueError):
            check.checked_panel(plan, rows, broken)
        with self.assertRaises(ValueError):
            check.checked_panel(plan, rows, dict(scores, complete=False))
