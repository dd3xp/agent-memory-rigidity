from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import distant49_design as original
from rigidity_benchmark import distant49b_design as design
from rigidity_benchmark import distant49b_score as score
from rigidity_benchmark import distant49b_trial as trial


class Continuation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = original.build("35"*32)
        cls.bits = [0, 1]*96
        cls.prior = [trial.acquire(g, trial.scripted)[0] for g in cls.plan["schedule"][:4]]
        with TemporaryDirectory() as folder:
            cls.report, cls.audit = trial.execute(Path(folder), cls.plan, trial.scripted, cls.bits, prior=cls.prior)

    def test_disjoint(self):
        allowed = design.allowed_slots(self.plan)
        self.assertEqual({a["slot"] for a in self.audit}, set(allowed))
        self.assertEqual(len(allowed), 406)
        self.assertEqual(518, design.ATTEMPT_CAP+16)
        for g in self.plan["schedule"][:6]:
            self.assertTrue(set(g["acquisition"]).isdisjoint(allowed))
            for x in g["sequence"]:
                self.assertEqual(x["slot"] in allowed, g["owner"] <= 4)
        assigned = original.assign(self.plan, self.bits)
        self.assertTrue(all(r["arm"] == assigned[r["slot"]] for r in self.report["rows"]))

    def test_missing_is_never_a_confirmatory_result(self):
        agg = score.aggregate(self.plan, self.report)
        self.assertIsNone(agg["primary"])
        self.assertEqual(agg["enrollment"]["fresh_admitted"], 18)
        self.assertEqual(agg["repriced"]["slope"]["tied"], 22)
        self.assertEqual(agg["missing"]["repriced"]["sign_margin"], [-2, 2])
        self.assertEqual(agg["untouched"]["repriced"]["net_old"], [18]*4)
        self.assertEqual(agg["repriced"]["all_eight_delivered"]["paired_work"], [264]*4)
        self.assertAlmostEqual(agg["missing"]["stable"]["low"], -16/240)

    def test_extreme_bounds(self):
        self.assertIsNone(score.missing_bounds(score.linear([])))
        x = score.missing_bounds(score.linear([8]*3))
        self.assertEqual(x["low"], .16)
        self.assertEqual(x["high"], .8)
        self.assertEqual(x["sign_margin"], [1, 5])

    def test_no_filling_missing_inputs(self):
        with TemporaryDirectory() as folder:
            for p in ([], self.prior[::-1]):
                with self.assertRaises(ValueError):
                    trial.execute(Path(folder), self.plan, self.fail, self.bits, prior=p)

    def test_no_retry_on_unknown(self):
        seen = []

        def fail(req):
            seen.append(req.slot)
            raise ConnectionError()

        with TemporaryDirectory() as folder, self.assertRaises(ConnectionError):
            trial.execute(Path(folder), self.plan, fail, self.bits, prior=self.prior)
        self.assertEqual(seen, [self.plan["schedule"][6]["acquisition"][0]])

    def test_truncated_or_swapped_report(self):
        bad = deepcopy(self.report)
        bad["rows"].pop()
        with self.assertRaises(ValueError):
            score.aggregate(self.plan, bad)
        bad = deepcopy(self.report)
        bad["allocation"] = [1-b for b in self.bits]
        with self.assertRaises(ValueError):
            score.aggregate(self.plan, bad)

    def test_changed_group_or_broken_admission(self):
        bad = deepcopy(self.plan)
        bad["schedule"].reverse()
        with self.assertRaises(ValueError):
            design.allowed_slots(bad)
        notes = deepcopy(self.prior)
        notes[0]["note"] = None
        with TemporaryDirectory() as folder:
            report, audit = trial.execute(Path(folder), self.plan, trial.scripted, self.bits, prior=notes)
        agg = score.aggregate(self.plan, report)
        self.assertEqual(agg["enrollment"]["admitted"], 21)
        self.assertEqual(len(audit), 390)
        self.assertEqual(agg["enrollment"]["evaluations"], 336)
