from collections import Counter
from copy import deepcopy
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import crossed48_design as d
from rigidity_benchmark import crossed48_trial as trial
from rigidity_benchmark import crossed48_score as score
from rigidity_benchmark.price44_check import scripted
from rigidity_benchmark.rollup43_check import fixture


def distinguish(req):
    if req.memory and int(req.slot.split("-")[1]) % 6 == 0:
        return fixture(req, "save_workflow", dict(workflow="independent"))
    if req.content.get("saved_experience") == "independent":
        bits = d.wide.optimize(req.content["job"])[1]
        return fixture(req, "publish_rollup", {n: d.wide.ORDERS[int(b)]
                       for n, b in zip(d.wide.NAMES, bits, strict=True)})
    return scripted(req)


class CrossedScore(unittest.TestCase):
    def test_all_possible_equal_splits(self):
        for m in range(5):
            mass = Counter(2*sum(x < m for x in subset)-m for subset in combinations(range(4), 2))
            self.assertEqual(score.differences(m), mass)

    def test_tail_and_invariance(self):
        for numbers in ([2, 2, 0, 0], [0, 0, 2, 2]):
            cell = score.contrasts(numbers)
            self.assertEqual(cell["note_squared"], 1)
            self.assertEqual(cell["task_squared"], 0)
            self.assertEqual(score.exact([cell])["numerator"], 2)
            self.assertFalse(score.exact([cell])["signal"])
            self.assertEqual(score.exact([cell]*2)["p"], 4/1296)
            self.assertTrue(score.exact([cell]*2)["signal"])

    def test_task_only_and_reversal(self):
        task = score.contrasts([2, 0, 2, 0])
        self.assertEqual(task["task_squared"], 1)
        self.assertEqual(task["note_squared"], 0)
        self.assertEqual(score.exact([task]*20)["p"], 1)
        self.assertEqual(score.exact([score.contrasts([2, 0, 0, 2])])["p"], 1)
        self.assertIsNone(score.exact([]))

    def test_preserve_negative_estimates(self):
        self.assertEqual(score.contrasts([1]*4)["note_squared"], -0.25)
        self.assertEqual(score.contrasts([1]*4)["disagreements"], 4)


class CrossedTrial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = d.build("a"*64)
        cls.codes = [n % 30 for n in range(80)]
        with TemporaryDirectory() as tmp:
            cls.report, cls.audit = trial.execute(Path(tmp)/"suite", cls.plan, distinguish, cls.codes, workers=2)

    def test_workflow_signature(self):
        self.assertEqual(len(self.audit), 460)
        s = score.summarize(self.plan, self.report)
        self.assertEqual(s["registered"]["statistic"], 80)
        self.assertEqual(s["registered"]["pairs"], 20)
        self.assertEqual(sum(r["product"] for r in s["groups"] if not r["changed"]), 0)

    def test_block_exclusions(self):
        histories = deepcopy(self.report["histories"])
        histories[0]["note"] = None
        histories[2]["old"][1] = dict(status="blocked", operations=0, plan=None, cost=0,
                                      charges={}, totals=None, delivered=False)
        histories[5]["note"] = histories[4]["note"]
        req, pin = trial.freeze(self.plan, histories, self.codes)
        self.assertEqual(len(req), 320)
        self.assertEqual(pin["jobs"], 64)
        self.assertTrue(pin["enrollment"][2]["sham"])

    def test_drift_and_missing_data(self):
        for change in ("rows", "assignment", "exposure", "cost"):
            r = deepcopy(self.report)
            if change == "rows":
                r["rows"].pop()
            elif change == "assignment":
                r["allocation"][0] += 1
            elif change == "exposure":
                r["rows"][0]["arm"] = "unknown"
            else:
                r["rows"][0]["outcome"]["cost"] += 1
            with self.assertRaises(ValueError):
                score.summarize(self.plan, r)

    def test_offline_checkpoint_lock(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)/"suite"
            trial.save_same(folder/"allocation.json", self.codes)
            with self.assertRaises(ValueError):
                trial.execute(folder, self.plan, self.fail, [0]*80)

    def test_rare_repeat_noise(self):
        # Independent fair coin in each of eight decisions. Both corrected squares average to zero.
        cases = [score.contrasts([(i >> (2*j) & 3).bit_count() for j in range(4)]) for i in range(256)]
        for k in ("note_squared", "task_squared", "product"):
            self.assertEqual(sum(x[k] for x in cases), 0)
