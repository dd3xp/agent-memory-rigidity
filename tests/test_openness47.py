import json
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from rigidity_benchmark import openness47_design as d
from rigidity_benchmark import openness47_trial as t
from rigidity_benchmark import openness47_score as score
from rigidity_benchmark.price44_request import execute_plan


class OpennessTrial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = d.build(dict(seed="2"*64, coins="10"*128))
        with TemporaryDirectory() as tmp:
            cls.report, cls.audit = t.execute(Path(tmp), cls.plan, t.scripted, workers=2)

    def test_primary_separates_harm_from_openness(self):
        s = score.summarize(self.plan, self.report)
        self.assertEqual(len(self.audit), 608)
        self.assertEqual(s["registered"]["tied"], 32)
        self.assertEqual(s["registered"]["p"], 1)
        self.assertEqual(sum(x["cost"] for x in s["cells"]), 1152)
        self.assertEqual(sum(x["old_cost"] for x in s["cells"]), 1152)
        self.assertTrue(all(x["joint"] == 32 for x in s["cells"]))

    def test_contrast_by_history(self):
        report = deepcopy(self.report)
        for row in report["rows"]:
            if row["arm"] == "procedure" and row["changed"] and row["width"] == 2:
                group = self.plan["schedule"][row["owner"]-1]
                row["outcome"] = execute_plan(d.task(group, item=row),
                                              d.display(d.B, group["names"]), "submitted")
        result = score.summarize(self.plan, report)["registered"]
        self.assertEqual((result["positive"], result["mean"]), (32, 1))
        self.assertTrue(result["positive_support"])

    def test_no_workflow_or_old_deliveries(self):
        histories = deepcopy(self.report["histories"])
        histories[0]["note"] = None
        for i in range(2):
            job = d.task(self.plan["schedule"][1], old=i)
            histories[1]["old"][i] = execute_plan(job, None, "invalid")
        requests, pin = t.freeze(self.plan, histories)
        self.assertEqual(pin["pairs"], 240)
        self.assertEqual(len(requests), 480)
        self.assertFalse(any(x["admitted"] for x in pin["enrollment"][:2]))

    def test_only_workflow_differs(self):
        requests, _ = t.freeze(self.plan, self.report["histories"])
        req = next(r for r in requests.values() if "saved_experience" not in r.content)
        facts = req.content["historical_facts"]
        self.assertEqual(len(facts), 2)
        self.assertTrue(all(set(x) == {"job", "accepted", "cost", "totals"} for x in facts))
        req.content["previous_receipt"] = {}
        with self.assertRaises(ValueError):
            t.pair_digest(req, facts, None)

    def test_non_submission_does_not_drop_history(self):
        report = deepcopy(self.report)
        row = next(x for x in report["rows"] if x["changed"] and x["width"] == 16
                   and x["arm"] == "procedure")
        job = d.task(self.plan["schedule"][row["owner"]-1], item=row)
        row["outcome"] = execute_plan(job, None, "output_limit")
        result = score.summarize(self.plan, report)
        self.assertEqual(result["registered"]["negative"], 1)
        self.assertEqual(result["registered"]["histories"], 32)
        self.assertEqual(sum(x["joint"] for x in result["cells"]), 255)

    def test_reject_tamper_and_missing(self):
        for change in ("cost", "missing", "duplicate", "owner"):
            r = deepcopy(self.report)
            if change == "cost":
                r["rows"][0]["outcome"]["cost"] += 1
            elif change == "missing":
                r["rows"].pop()
            elif change == "duplicate":
                r["rows"].append(r["rows"][0])
            else:
                r["histories"][0]["owner"] = -1
            with self.assertRaises(ValueError):
                score.summarize(self.plan, r)

    def test_exact_sign(self):
        self.assertIsNone(score.sign_check([])["p"])
        self.assertEqual(score.sign_check([1]*5+[0]*27)["p"], 1/16)
        self.assertTrue(score.sign_check([-2]*6+[0]*26)["reverse_support"])
        self.assertFalse(score.sign_check([1]*22+[-1]*10)["positive_support"])
        self.assertTrue(score.sign_check([1]*23+[-1]*9)["positive_support"])

    def test_attempt_limit_and_no_fallback(self):
        req = next(iter(t.freeze(self.plan, self.report["histories"])[0].values()))
        body = req.wire_bytes()
        send = t.bounded_sender(lambda *args: True)
        with self.assertRaises(ValueError):
            send(None, body, None, "other")
        config = json.loads(body)
        config["generationConfig"]["thinkingConfig"]["thinkingLevel"] = "LOW"
        with self.assertRaises(ValueError):
            send(None, json.dumps(config).encode(), None, "google")
        for _ in range(736):
            self.assertTrue(send(None, body, None, "google"))
        with self.assertRaises(RuntimeError):
            send(None, body, None, "google")
