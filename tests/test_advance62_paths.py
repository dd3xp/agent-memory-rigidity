"""Secondary checks use artificial histories only."""

from copy import deepcopy
from random import Random
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest

from rigidity_benchmark import advance62_check as checks
from rigidity_benchmark import advance62_design as design
from rigidity_benchmark import advance62_paths as paths
from rigidity_benchmark import advance62_request as request
from rigidity_benchmark import advance62_score as score
from rigidity_benchmark import advance62_trial as trial
from rigidity_benchmark.inspection_timing import FINISH


def make(row, inspect=None, delivery=None):
    steps = request.opening(row)
    if inspect is not None:
        steps += (("inspect" if inspect else "waive",)*2,)
    if delivery:
        steps += (tuple(FINISH[i] for i in delivery),)
    row["outcome"] = score.trace(row, steps)


class SummaryChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = design.build("42"*32)
        with TemporaryDirectory() as tmp:
            cls.report, _ = trial.execute(Path(tmp)/"run", cls.plan, trial.scripted, [0, 1]*20)
        cls.stats = score.summarize(cls.plan, cls.report)
        cls.paths = paths.aggregate(cls.plan, cls.report, cls.stats)

    def audit(self, report):
        stats = score.summarize(self.plan, report)
        projections = paths.aggregate(self.plan, report, stats)
        checks.verify(stats, projections)
        return stats, projections

    def test_all_path_prices(self):
        for g in self.plan["schedule"]:
            for r in g["sequence"][::2]:
                for inspect in (True, False):
                    for i in range(8):
                        for j in range(8) if inspect else (i,):
                            row = dict(r)
                            make(row, inspect, (i, j))
                            record = paths.decode(r["cell"], row["outcome"])
                            self.assertEqual(record.paid, sum(paths.invoice(r["cell"], inspect, (i, j))))
        self.assertEqual(paths.minimum("C10", True), 70)
        self.assertEqual(paths.minimum("C10", False), 68)

    def test_mixed_exits(self):
        rng = Random(904)
        for _ in range(32):
            report = deepcopy(self.report)
            for r in report["rows"]:
                ends = rng.randrange(10)
                opening = bool(rng.randrange(2))
                a, b = rng.randrange(8), rng.randrange(8)
                make(r, opening if ends else None, (a, b if opening else a) if ends > 1 else None)
            self.audit(report)

    def test_directed_screen(self):
        self.assertEqual(self.paths["A4_omit_one"], {"signed": [7, 7], "total": [28, 28]})
        lo = self.paths["matched"]["4"]
        self.assertEqual(lo["interaction"], 8)
        self.assertEqual(lo["arms"]["facts"]["mapped"], 8)
        self.assertEqual(lo["arms"]["procedure"]["only_C_checked"], 8)
        self.assertEqual(lo["arms"]["procedure"]["stable"]["follow_both"], 8)
        self.assertTrue(checks.verify(self.stats, self.paths)["practiced_specific"])

    def test_interaction_can_come_from_the_facts_arm(self):
        swapped = deepcopy(self.report)
        for row in swapped["rows"]:
            if row["cell"] == "C4":
                make(row, False, (7, 7))
        stats, ext = self.audit(swapped)
        self.assertTrue(stats["screens"]["practiced_specific"])
        lo = ext["matched"]["4"]
        self.assertEqual(lo["interaction"], 8)
        self.assertEqual(lo["arms"]["facts"]["only_B_checked"], 8)
        self.assertEqual(lo["arms"]["procedure"]["waived_both"], 8)

    def test_penalty_can_be_offset(self):
        report = deepcopy(self.report)
        for r in report["rows"]:
            if r["cell"] == "A4" and r["arm"] == "facts":
                make(r, True, (3, 1))
        stats, ext = self.audit(report)
        self.assertEqual(ext["A4_direction_by_cost"]["forward"]["less"], 8)
        self.assertEqual(stats["cells"]["A4"]["pairs"]["second_gap"], 32)
        self.assertLess(stats["cells"]["A4"]["pairs"]["joint_gap"], 0)
        self.assertFalse(stats["screens"]["replication"])

    def test_equal_bills_can_conceal_different_paths(self):
        report = deepcopy(self.report)
        for r in report["rows"]:
            if r["cell"] == "B4":
                make(r, False, (0, 0))
            if r["cell"] == "C4":
                make(r, True, (0, 1))
        _, ext = self.audit(report)
        info = ext["matched"]["4"]["arms"]["facts"]
        self.assertEqual((info["mapped"], info["same_bill"]), (0, 8))
        self.assertEqual(info["stable"]["keep_practiced"], 8)

    def test_omission_not_a_screen(self):
        self.assertIsNone(paths.omit_one([1]*7, [4]*7))
        self.assertEqual(paths.omit_one([0, -1, 1, 1, 1, 0, 0, 0], [0, -4, 4, 4, 4, 0, 0, 0]),
                         dict(signed=[1, 3], total=[4, 12]))

    def test_missing_actions_excluded_from_both_terms(self):
        report = deepcopy(self.report)
        for r in report["rows"]:
            if r["cell"] == "B4" and r["owner"] <= 3 and r["arm"] == "facts":
                make(r)
        stats, ext = self.audit(report)
        self.assertEqual(stats["twins"]["4"]["missing_decisions"], 3)
        self.assertEqual(ext["matched"]["4"]["arms"]["procedure"]["only_C_checked"], 5)
        self.assertFalse(stats["screens"]["practiced_specific"])

    def test_independent_join(self):
        scrambled = deepcopy(self.report)
        scrambled["rows"].reverse()
        self.assertEqual(paths.aggregate(self.plan, scrambled, self.stats), self.paths)
        scrambled["rows"][3] = scrambled["rows"][7]
        with self.assertRaises(ValueError):
            paths.aggregate(self.plan, scrambled, self.stats)

    def test_corrupted_receipt(self):
        report = deepcopy(self.report)
        report["rows"][0]["outcome"]["paid"][1] += 4
        with self.assertRaises(ValueError):
            paths.aggregate(self.plan, report, self.stats)

    def test_corrupted_aggregates(self):
        edits = [
            ("cells", "A4", "pairs", "joint_gap"),
            ("cells", "B4", "pairs", "missing"),
            ("cells", "C4", "procedure", "forced_paid"),
            ("cells", "B10", "facts", "optimum"),
            ("twins", "4", "directions", "forward", "same"),
            ("twins", "10", "signed_B_minus_C", "net"),
        ]
        for path in edits:
            doc = deepcopy(self.stats)
            cur = doc
            for k in path[:-1]:
                cur = cur[k]
            cur[path[-1]] += 1
            with self.assertRaises(ValueError):
                checks.verify(doc, self.paths)

    def test_corrupted_supplement(self):
        changed = deepcopy(self.paths)
        changed["matched"]["4"]["arms"]["facts"]["only_C_checked"] += 1
        with self.assertRaises(ValueError):
            checks.verify(self.stats, changed)
        altered = deepcopy(self.paths)
        altered["A4_omit_one"]["signed"][0] -= 1
        with self.assertRaises(ValueError):
            checks.verify(self.stats, altered)
