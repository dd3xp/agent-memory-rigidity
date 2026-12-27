import json
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import distant49_aggregate as results
from rigidity_benchmark import distant49_design as design
from rigidity_benchmark import distant49_trial as trial
from rigidity_benchmark import distant_request as api


class Totals(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = design.build("ce"*32)
        with TemporaryDirectory() as name:
            cls.report, _ = trial.execute(Path(name), cls.plan, trial.scripted, [0]*192, workers=2)

    def test_all_delivered(self):
        x = results.aggregate(self.plan, self.report)
        self.assertEqual(x["enrollment"]["practice_wins"], [0, 0, 24])
        self.assertEqual([s["repriced"]["slope"]["n"] for s in x["layouts"]], [6]*4)
        self.assertEqual(x["primary"]["p"], 1)
        self.assertEqual(x["repriced"]["net_old"], [24]*4)
        self.assertEqual(x["stable"]["net_old"], [0]*4)
        self.assertEqual(x["repriced"]["all_eight_delivered"]["paired_work"], [288]*4)
        for c in x["cells"]:
            self.assertEqual(c["residual_cost"], 0)
            self.assertEqual(c["procedure"]["accepted_by_edits"], {"0": 24})
            self.assertEqual(c["facts"]["edits_delivered"], int(c["changed"])*144)
        for field in ("workflow", "owner", "slot", "response_id", "payload", "note", "allocation"):
            self.assertNotIn('"'+field+'"', json.dumps(x))

    def test_failed_and_absent_arms(self):
        report = deepcopy(self.report)
        for r in report["rows"]:
            if r["owner"] < 3 and r["changed"] and r["arm"] == "procedure" and r["width"] == 4:
                j = design.job(self.plan["schedule"][r["owner"]-1], r)
                r["outcome"] = (api.execute(j, "1"*17, "submitted") if r["owner"] == 1 else
                                api.execute(j, None, "invalid"))
        x = results.aggregate(self.plan, report)
        c = next(y for y in x["cells"] if y["changed"] and y["width"] == 4)
        self.assertEqual(x["primary"]["positive"], 2)
        self.assertEqual(x["primary"]["mean_slope"], 6/240)
        self.assertEqual(c["procedure"]["submitted"], 23)
        self.assertGreater(c["procedure"]["rejected_charge"], 0)
        self.assertEqual((c["procedure"]["delivered"], c["paired"]["n"]), (22, 22))
        self.assertEqual(x["repriced"]["all_eight_delivered"]["histories"], 22)
        self.assertEqual(x["repriced"]["endpoints"]["total"], 2)
        self.assertEqual(x["repriced"]["adjacent"][0]["positive"], 2)
        self.assertEqual(x["repriced_minus_stable"]["total"], 6)
        self.assertEqual(x["repriced"]["slope"]["drop_one_mean_range"], [3/230, 6/230])

    def test_zero_enrolled_is_unestimated(self):
        r = deepcopy(self.report)
        for h, e in zip(r["histories"], r["enrollment"]):
            h["note"] = None
            e.update(admitted=False, valid=False)
        r["rows"] = []
        totals = results.aggregate(self.plan, r)
        self.assertIsNone(totals["primary"])
        self.assertIsNone(totals["stable"]["slope"]["mean_slope"])
        self.assertTrue(all(x["histories"] == 0 for x in totals["cells"]))
        self.assertIsNone(results.linear([2])["drop_one_mean_range"])

    def test_costs_split_on_joint_deliveries_only(self):
        report = deepcopy(self.report)
        for row in report["rows"]:
            if row["changed"] and row["arm"] == "procedure" and row["width"] == 52:
                j = design.job(self.plan["schedule"][row["owner"]-1], row)
                chosen, = [p for p, price in design.jobs.options(j).items() if price == 64]
                row["outcome"] = api.execute(j, trial.encode(chosen), "submitted")
        x = results.aggregate(self.plan, report)
        c = x["cells"][-1]
        self.assertEqual(c["paired"]["total"], 48)
        self.assertEqual(c["old_cost"], 0)
        self.assertEqual(c["residual_cost"], 48)
        self.assertTrue(x["primary"]["downward"])
