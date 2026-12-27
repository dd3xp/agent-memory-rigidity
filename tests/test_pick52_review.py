import json
from copy import deepcopy
from pathlib import Path
from unittest import TestCase

from rigidity_benchmark import pick52_review as review
from rigidity_benchmark import pick52_design as d
from rigidity_benchmark import pick52_score as score
from tests.test_pick52_reach import manufactured


class GroupChecks(TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.plan = json.loads((root/"research/benchmark-results"/d.STUDY/"plan.json").read_bytes())
        cls.report = manufactured(cls.plan, "procedure")
        cls.scores = score.summarize(cls.plan, cls.report)

    def test_public_roster(self):
        result = review.review(self.plan, self.report, self.scores)
        self.assertEqual(result["pairs"], 60)
        self.assertEqual(result["reach_by_arm"], dict(procedure=3, facts=3))
        self.assertTrue(all(r["joint"] == r["n"] for r in result["registered_groups"]))

    def test_one_miss_does_not_charge_theoretical_savings(self):
        report = deepcopy(self.report)
        row = next(r for r in report["rows"] if r["changed"] and r["width"] == 60 and r["arm"] == "facts")
        row["outcome"] = dict(choices=None, accepted=False, status="invalid", cost=0, error=None)
        partner = next(r for r in report["rows"] if r["scene"] == row["scene"] and r["arm"] == "procedure")
        group = next(g for g in self.plan["schedule"] if g["owner"] == row["owner"])
        partner["outcome"] = dict(choices=d.encode(group, d.OLD), accepted=True, status="submitted", cost=24, error=0)
        scores = score.summarize(self.plan, report)
        result = review.review(self.plan, report, scores)
        case = next(r for r in result["registered_groups"] if r["changed"] and r["many"] == row["many"])
        self.assertEqual((case["gap_other"], case["gap_miss"], case["joint_price_sum"]), (0, 1, 0))
        self.assertEqual(case["joint"], 11)
        wrong = deepcopy(case)
        wrong["joint"] += 1
        with self.assertRaises(ValueError):
            review.verify_counts(wrong, True, False)

    def test_disagreeing_frozen_scores_rejected(self):
        with self.assertRaises(ValueError):
            review.review(self.plan, self.report, dict(self.scores, matched=0))

    def test_zero_admission(self):
        report = deepcopy(self.report)
        for h in report["histories"]:
            h["note"] = None
        report["rows"] = []
        report["enrollment"] = score.admissions(self.plan, report["histories"])
        result = review.review(self.plan, report, score.summarize(self.plan, report))
        self.assertEqual(result, dict(admissions=0, pairs=0, gate=None))

    def test_joint_cost_direction(self):
        for old_arm, sign in (("facts", -1), ("procedure", 1)):
            report = deepcopy(self.report)
            for r in report["rows"]:
                if r["arm"] != old_arm or r["width"] == 1 or not r["changed"]:
                    continue
                g = next(g for g in self.plan["schedule"] if g["owner"] == r["owner"])
                r["outcome"] = dict(choices=d.encode(g, d.OLD), accepted=True, status="submitted", cost=24, error=0)
            result = review.review(self.plan, report, score.summarize(self.plan, report))
            for c in result["registered_groups"]:
                if c["changed"] and c["many"] is not None:
                    self.assertEqual(c["gap_other"], sign*12)
                    self.assertEqual(c["gap_miss"], 0)
                    self.assertEqual(c["joint_price_sum"], sign*144)
                    self.assertEqual(c[old_arm]["old_vs_other_work"], 144)

    def test_reach_requires_same_histories(self):
        report = deepcopy(self.report)
        for r in report["rows"]:
            if not r["changed"] or r["width"] < 60:
                continue
            if (r["owner"], r["arm"]) not in ((1, "facts"), (2, "procedure")):
                continue
            g = next(g for g in self.plan["schedule"] if g["owner"] == r["owner"])
            r["outcome"] = dict(choices=d.encode(g, d.OLD), accepted=True, status="submitted", cost=24, error=0)
        scores = score.summarize(self.plan, report)
        out = review.review(self.plan, report, scores)
        self.assertEqual(out["reach_by_arm"], dict(procedure=2, facts=2))
        self.assertEqual(scores["coverage"], 1)
        self.assertFalse(out["gate"])
