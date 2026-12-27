"""Adversarial controls for independent workflow and unselected-row responses."""

from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import relay59_design as d
from rigidity_benchmark import relay59_score as s
from rigidity_benchmark import relay59_trial as t
from rigidity_benchmark.rollup43_check import fixture


class RivalCorrection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = d.build("7"*64)
        with TemporaryDirectory() as path:
            folder = Path(path)/"suite"
            cls.report, cls.audit = t.execute(folder, cls.plan, t.scripted, [0]*36)
            cls.pin = json.loads((folder/"locked.json").read_bytes())

    def result(self, rule):
        report = deepcopy(self.report)
        for r in report["rows"]:
            g = self.plan["schedule"][r["owner"]-1]
            idx = rule(g, r)
            value = g["fixes"][idx] if type(idx) is int else idx
            move = dict(action="correct", boxes=value) if value is not None else None
            r["outcome"] = s.assigned_trace(r, move)
        return s.summarize(self.plan, report)

    def test_all_correct(self):
        self.assertEqual((len(self.audit), len(self.pin["hashes"])), (102, 72))
        self.assertEqual(sum(v["stage"] == "assigned" for v in self.audit), 72)
        self.assertEqual(sum(map(len, self.pin["hashes"].values())), 72)
        z = s.summarize(self.plan, self.report)
        self.assertTrue(z["stop_relay_scaling"])
        for cell in z["cells"].values():
            self.assertEqual((cell["pairs"], cell["joint"], cell["joint_work_per_arm"]), (12, 12, 48))
        for r in self.report["rows"]:
            self.assertIsNone(r["outcome"]["first"])
            self.assertEqual(r["outcome"]["events"][0][0], "assigned")

    def test_fixed_repetition_cancels(self):
        z = self.result(lambda g, r: g["role"] if r["arm"] == "procedure" else r["goal"])
        self.assertTrue(z["stop_relay_scaling"])
        self.assertEqual([z["H"][k]["numerator"] for k in ("present", "absent", "difference")], [12, 12, 0])
        self.assertEqual(z["V"]["procedure"]["all"]["numerator"], 0)

    def test_symmetric_old_return(self):
        for arm in d.ARMS:
            def switch(g, r):
                return g["role"] if r["arm"] == arm and g["role"] == r["visible"] else r["goal"]
            z = self.result(switch)
            self.assertTrue(z["flags"]["amplification" if arm == "procedure" else "reverse"])
            self.assertEqual(sum(z["flags"].values()), 1)
            self.assertEqual(z["cells"]["present"][arm]["old_vs_success"], 12)

    def test_both_follow_or_avoid(self):
        for follow in (True, False):
            def rule(g, r):
                return r["visible"] if follow else 3-r["visible"]-r["goal"]
            z = self.result(rule)
            self.assertEqual(z["H"]["difference"]["numerator"], 0)
            self.assertTrue(z["flags"]["common_alignment" if follow else "common_avoidance"])
            self.assertEqual(sum(z["flags"].values()), 1)
            for arm in d.ARMS:
                q = z["V"][arm]["all"]
                self.assertEqual(q["follow" if follow else "oppose"], 18)
                self.assertEqual(q["numerator"], 36 if follow else -36)
                self.assertEqual(z["cells"]["present" if follow else "absent"][arm]["old_both_failed"], 12)

    def test_missing_and_invalid_in_opportunity_count(self):
        z = self.result(lambda g, r: None if r["arm"] == "procedure" else "AA")
        for cell in z["cells"].values():
            self.assertEqual((cell["procedure"]["missing"], cell["facts"]["invalid"]), (12, 12))
            self.assertEqual(cell["facts"]["failed_work"], 24)
            self.assertEqual(cell["neither"], 12)
        self.assertTrue(z["stop_relay_scaling"])

    def test_block_and_history_support(self):
        views = s.panels(self.plan, self.report)[1]
        for v, counts in [(views, [2, 2, 2, 1, -1, 0]), (views, [1, 1, 0, 1, 0, 0]),
                          (views[:-1], [2, 2, 2, 2, 2])]:
            self.assertFalse(s.direction(v, counts, 2)["positive"])
        self.assertTrue(s.direction(views, [1, 1, 0, 1, 1, 0], 2)["positive"])

    def test_no_training_admission(self):
        def decline(req):
            return fixture(req, "save_workflow", dict(workflow="")) if req.memory else t.scripted(req)
        with TemporaryDirectory() as path:
            report, audit = t.execute(Path(path)/"suite", self.plan, decline, [1]*36)
        self.assertEqual(len(audit), 30)
        self.assertFalse(s.summarize(self.plan, report)["estimate"])
        self.assertEqual(report["rows"], [])

    def test_reject_forged_choice_or_score(self):
        for field, value in (("first", dict(action="dispatch", relay="R99")), ("delivered", False)):
            clone = deepcopy(self.report)
            clone["rows"][0]["outcome"][field] = value
            with self.assertRaises(ValueError):
                s.summarize(self.plan, clone)

    def test_send_cap(self):
        req = t.api.decide("formal-0001", d.material(self.plan["schedule"][0]["practice"][0]), [])
        sent = []
        sender = t.bounded_sender(lambda *args: sent.append(1))
        for _ in range(d.ATTEMPT_CAP):
            sender(None, req.wire_bytes(), None, "google")
        with self.assertRaises(ValueError):
            sender(None, req.wire_bytes(), None, "google")
        self.assertEqual(len(sent), 112)
