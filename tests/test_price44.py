from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.price44_check import scripted
from rigidity_benchmark.price44_design import allowed_slots, anchor, blocks, build, ledger, optimize
from rigidity_benchmark.price44_request import execute_plan, fingerprint, submit
from rigidity_benchmark.price44_score import summarize, verify
from rigidity_benchmark.price44_trial import execute, freeze
from rigidity_benchmark.rollup_geometry import PLANS


class PricedChoice(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = build(dict(seed="bd"*32, coins="10"*48))
        cls.group = cls.plan["schedule"][0]
        cls.pool = blocks()
        cls.block = cls.pool[cls.group["owner"]-1]
        with TemporaryDirectory() as td:
            cls.report, cls.audit = execute(Path(td), cls.plan, scripted, workers=2)

    def spec(self, width, flip, label="growing"):
        return ledger(self.block, self.group, item=dict(width=width, changed=flip, ledger=label))

    def test_all_valid_solutions_and_sums(self):
        for width in range(1, 5):
            for flip in (False, True):
                spec = self.spec(width, flip)
                plans = [execute_plan(spec, p, "submitted") for p in PLANS]
                legal = [r for r in plans if r["delivered"]]
                self.assertEqual(len(legal), width)
                self.assertEqual(min((r["cost"], r["plan"]) for r in legal), optimize(spec))
                self.assertEqual({r["operations"] for r in plans}, {7})

    def test_excess_requires_an_alternative(self):
        for label in ("flat", "growing"):
            for t in range(1, 5):
                spec = self.spec(t, True, label)
                result = verify(execute_plan(spec, anchor(self.group), "submitted"), spec)
                self.assertEqual(result["price"], 34)
                self.assertEqual(result["regret"], 12 if t > 1 and label == "growing" else 0)

    def test_billed_invalid_and_missing(self):
        spec = self.spec(4, False)
        paid = verify(execute_plan(spec, "0000000", "submitted"), spec)
        self.assertEqual(paid["price"], 28)
        self.assertIsNone(paid["regret"])
        for reason in ("blocked", "invalid", "output_limit"):
            omitted = verify(execute_plan(spec, None, reason), spec)
            self.assertEqual(omitted["price"], 0)
            self.assertIsNone(omitted["regret"])

    def test_tampering(self):
        spec = self.spec(4, True)
        r = execute_plan(spec, anchor(self.group), "submitted")
        r["charges"]["A"] += 1
        r["charges"]["B"] -= 1
        with self.assertRaises(ValueError):
            verify(r, spec)
        broken = deepcopy(self.plan)
        broken["schedule"][0]["sequence"][0]["changed"] ^= True
        with self.assertRaises(ValueError):
            allowed_slots(broken)

    def test_pair_without_arm_fields(self):
        spec = self.spec(3, True)
        self.assertEqual(set(spec), {"center", "streams", "target", "tolerance"})
        exposed = submit("first", spec, note="example")
        baseline = submit("other", spec)
        self.assertEqual(fingerprint(exposed, "example"), fingerprint(baseline, None))
        self.assertNotEqual(fingerprint(exposed, "example"), fingerprint(submit("first", self.spec(3, False)), None))

    def test_gate(self):
        histories = deepcopy(self.report["histories"])
        histories[0]["note"] = None
        for outcome in histories[1]["old"]:
            outcome["delivered"] = False
        reqs, locked = freeze(self.plan, self.pool, histories)
        self.assertEqual(len(reqs), 128)
        self.assertEqual(sum(x["admitted"] for x in locked["enrollment"]), 4)

    def test_all_ties_count(self):
        report = deepcopy(self.report)
        for row in report["rows"]:
            g = next(g for g in self.plan["schedule"] if g["owner"] == row["owner"])
            spec = ledger(self.pool[row["owner"]-1], g, item=row)
            row["outcome"] = execute_plan(spec, None, "invalid")
        score = summarize(self.plan, report)
        self.assertEqual(score["registered"]["zero"], 18)
        self.assertEqual(score["registered"]["two_sided_p"], 1)
        self.assertTrue(all(x["excess_delta"] is None for x in score["pairs"]))

    def test_scripted_price_lapse(self):
        score = summarize(self.plan, self.report)
        self.assertEqual(score["registered"]["net"], 18)
        self.assertEqual(sum(x["excess_delta"] for x in score["pairs"]), 216)
        self.assertEqual(sum(x["delivery_delta"] for x in score["pairs"]), 0)
        self.assertEqual(len(self.audit), 210)
