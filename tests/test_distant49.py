from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import distant49_design as design
from rigidity_benchmark import distant49_score as score
from rigidity_benchmark import distant49_trial as trial
from rigidity_benchmark import distant_request as api


class DistantTrial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = design.build("92"*32)
        cls.bits = [0, 1]*96
        with TemporaryDirectory() as folder:
            cls.report, cls.audit = trial.execute(Path(folder), cls.plan, trial.scripted, cls.bits, workers=2)

    def test_positive_and_reverse_trends(self):
        self.assertEqual(score.trend([0, 0, 1, 1]), 4)
        self.assertEqual(score.trend([1, 1, 1, 1]), 0)
        self.assertEqual(score.trend([1, 0, 0, -1]), -6)
        self.assertIsNone(score.sign_test([]))
        self.assertEqual(score.sign_test([0]*24)["p"], 1)
        self.assertFalse(score.sign_test([3]*5)["upward"])
        self.assertTrue(score.sign_test([3]*6+[0]*18)["upward"])
        self.assertTrue(score.sign_test([-3]*6)["downward"])
        self.assertFalse(score.sign_test([1]*12+[-8]*2)["upward"])

    def test_cost_and_geometry(self):
        results = score.summarize(self.plan, self.report)
        self.assertEqual(len(self.audit), 456)
        self.assertEqual(results["registered"]["tied"], 24)
        self.assertEqual(len(results["pairs"]), 192)
        self.assertEqual(sum(p["cost"] for p in results["pairs"]), 1152)
        for p in results["pairs"]:
            self.assertEqual(p["procedure"]["edits"], 0)
            self.assertEqual(p["facts"]["edits"], 6 if p["changed"] else 0)

    def test_real_changes_in_trajectory_identify_width(self):
        group = self.plan["schedule"]
        modified = deepcopy(self.report)
        for r in modified["rows"]:
            if r["arm"] == "procedure" and r["changed"] and r["width"] < 36:
                g = group[r["owner"]-1]
                j = design.job(g, r)
                plans = design.jobs.options(j)
                optimum = score.encode(min(plans, key=plans.get))
                r["outcome"] = api.execute(j, optimum, "submitted")
        result = score.summarize(self.plan, modified)["registered"]
        self.assertTrue(result["upward"])
        self.assertEqual((result["positive"], result["mean_slope"]), (24, .4))

    def test_rejected_actions_do_not_vanish(self):
        g = self.plan["schedule"][0]
        j = design.job(g, g["sequence"][0])
        row = score.verify(api.execute(j, "1"*17, "submitted"), j, score.anchor(g))
        self.assertFalse(row["delivered"] or row["old"] or row["absent"])
        self.assertGreater(row["price"], 0)
        for reason in ("invalid", "blocked", "output_limit"):
            row = score.verify(api.execute(j, None, reason), j, score.anchor(g))
            self.assertTrue(row["absent"])
            self.assertFalse(row["delivered"] or row["old"])
            self.assertIsNone(row["edits"])

    def test_excluded_histories_do_not_receive_new_jobs(self):
        sample = deepcopy(self.report["histories"])
        for i, h in enumerate(sample):
            absent = api.execute(self.plan["schedule"][i]["old"][0], None, "blocked")
            if i == 0:
                h["note"] = None
            if i in (1, 2):
                h["old"][:i] = [absent]*i
        requests, pin = trial.freeze(self.plan, sample, self.bits)
        self.assertEqual(len(requests), 22*16)
        self.assertEqual([e["admitted"] for e in pin["enrollment"][:3]], [False, True, False])
        for h in sample:
            h["note"] = None
        self.assertEqual(trial.freeze(self.plan, sample, self.bits)[0], {})

    def test_common_inputs(self):
        requests, pin = trial.freeze(self.plan, self.report["histories"], self.bits)
        for g in self.plan["schedule"]:
            for i in range(0, 16, 2):
                pair = [requests[x["slot"]] for x in g["sequence"][i:i+2]]
                views = [deepcopy(req.content) for req in pair]
                notes = [x.pop("saved_experience", None) for x in views]
                self.assertEqual(views[0], views[1])
                self.assertEqual(len(views[0]["historical_facts"]), 2)
                self.assertEqual(notes.count(None), 1)
                for req in pair:
                    self.assertEqual(pin["hashes"][req.slot], req.sha256)

    def test_tampering_or_missing_decisions_blocks_inference(self):
        for mutate in (lambda r: r["rows"].pop(),
                       lambda r: r["allocation"].__setitem__(0, 1),
                       lambda r: r["rows"][2]["outcome"].update(cost=0),
                       lambda r: r["rows"][1]["outcome"]["totals"].update(volume=1500),
                       lambda r: r["enrollment"][0].update(admitted=False)):
            damaged = deepcopy(self.report)
            mutate(damaged)
            with self.assertRaises(ValueError):
                score.summarize(self.plan, damaged)

    def test_attempt_cap_and_wrong_settings(self):
        send = trial.bounded_sender(lambda *args: True)
        cfg = dict(maxOutputTokens=8192, thinkingConfig=dict(thinkingLevel="HIGH"))
        body = json.dumps(dict(generationConfig=cfg)).encode()
        with self.assertRaises(ValueError):
            send("", body, "", "other")
        with self.assertRaises(ValueError):
            send("", body+b" "*32768, "", "google")
        for _ in range(design.ATTEMPT_CAP):
            self.assertTrue(send("", body, "", "google"))
        with self.assertRaises(RuntimeError):
            send("", body, "", "google")

    def test_worker_failure_cuts_off_further_sends(self):
        seen = []

        def broken(req):
            seen.append(req.slot)
            raise RuntimeError("unresolved")

        with TemporaryDirectory() as folder:
            with self.assertRaises(RuntimeError):
                trial.execute(Path(folder), self.plan, broken, self.bits)
            self.assertEqual(len(seen), 1)
            self.assertTrue((Path(folder)/"allocation.json").exists())
            self.assertFalse((Path(folder)/"locked.json").exists())
