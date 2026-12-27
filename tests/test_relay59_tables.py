"""Test the public grouped checks with simulated, malformed and partial histories."""

from copy import deepcopy
from pathlib import Path
from random import Random
import runpy
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import relay59_design as design
from rigidity_benchmark import relay59_score as score
from rigidity_benchmark.relay59_trial import execute, scripted


FOLDER = Path(__file__).resolve().parents[1]/"research"/"benchmark-results"/design.STUDY
verify = runpy.run_path(str(FOLDER/"check_tables.py"))["verify"]


class GroupedEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = design.build("9"*64)
        with TemporaryDirectory() as path:
            cls.source, _ = execute(Path(path)/"suite", cls.plan, scripted, [0, 1]*18)

    def totals(self, rule, enrolled=(1, 2, 3, 4, 5, 6)):
        report = deepcopy(self.source)
        for h in report["histories"]:
            if h["owner"] not in enrolled:
                h["note"] = None
        report["enrollment"] = score.enrollment(self.plan, report["histories"])
        report["rows"] = [r for r in report["rows"] if r["owner"] in enrolled]
        for row in report["rows"]:
            g = self.plan["schedule"][row["owner"]-1]
            choice = rule(g, row)
            boxes = g["fixes"][choice] if type(choice) is int else choice
            reply = None if boxes is None else dict(action="correct", boxes=boxes)
            row["outcome"] = score.assigned_trace(row, reply)
        return score.summarize(self.plan, report)

    def test_amplification_and_reverse(self):
        for arm in design.ARMS:
            table = self.totals(lambda g, r: g["role"] if r["arm"] == arm
                                and g["role"] == r["visible"] else r["goal"])
            verify(table)
            table["flags"]["amplification"] = not table["flags"]["amplification"]
            with self.assertRaises(ValueError):
                verify(table)

    def test_switch_counts_and_false_avoidance(self):
        for answer in (lambda g, r: r["visible"], lambda g, r: 3-r["goal"]-r["visible"]):
            table = self.totals(answer)
            verify(table)
            table["V"]["facts"]["stable"]["follow"] += 1
            with self.assertRaises(ValueError):
                verify(table)

    def test_incompatible_history_signs(self):
        # Both endpoints attain their positive maximum for everyone.
        # Each difference must be zero even though the marginal sum alone
        # could arise from some positive and some negative changes.
        table = self.totals(lambda g, r: g["role"] if r["arm"] == "procedure" else r["goal"])
        verify(table)
        table["H"]["difference"]["history_signs"] = [2, 2, 2]
        with self.assertRaises(ValueError):
            verify(table)

    def test_impossible_rejection_and_outcome_totals(self):
        table = self.totals(lambda g, r: None)
        verify(table)
        for k in ("old_both_failed", "old", "missing", "failed_work", "only", "other_route"):
            bad = deepcopy(table)
            bad["cells"]["absent"]["procedure"][k] += 1
            with self.assertRaises(ValueError):
                verify(bad)

    def test_no_individual_fields_or_small_group(self):
        for subset in ((1,), (1, 3), (1, 2, 3, 6)):
            table = self.totals(lambda g, r: r["goal"], subset)
            if len(subset) > 1:
                verify(table)
                table["detail"] = []
            with self.assertRaises(ValueError):
                verify(table)

    def test_partial_blocks_and_mixed_responses(self):
        rng = Random(96)

        def choose(g, r):
            different = next(m for k, m in r["routes"].items() if k not in (r["selected"], r["rival"]))
            return rng.choice([r["goal"], g["role"], r["visible"], 3-r["goal"]-r["visible"],
                               None, "?", "", "ABCDEFGHIJKL", design.repairs(r, different)])

        for subset in ((1, 2), (1, 4), (1, 2, 3), (2, 3, 5), (1, 2, 3, 4), (1, 2, 5, 6),
                       (2, 3, 4, 5, 6), (1, 2, 3, 4, 5, 6)):
            for _ in range(3):
                verify(self.totals(choose, subset))


if __name__ == "__main__":
    unittest.main()
