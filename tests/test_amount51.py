from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import amount51_design as design
from rigidity_benchmark import amount51_trial as trial
from rigidity_benchmark.amount51_score import summarize
from rigidity_benchmark.distant_request import execute as action
from rigidity_benchmark.rollup43_check import fixture


class MatchedAidTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = design.build("9"*64)
        cls.bits = [1, 0]*24
        with TemporaryDirectory() as folder:
            cls.panel, cls.audit = trial.execute(Path(folder)/"suite", cls.plan, trial.scripted, cls.bits)

    def test_matched(self):
        requests, pins = trial.freeze(self.plan, self.panel["histories"], self.bits)
        self.assertEqual(len(pins["hashes"]), 96)
        self.assertEqual(len(set(pins["hashes"].values())), 96)
        self.assertEqual(pins["jobs"], 24)
        self.assertEqual(len(self.audit), 105)
        for g in self.plan["schedule"]:
            for i in range(0, 32, 4):
                variants, originals = set(), set()
                for x in g["sequence"][i:i+4]:
                    req = requests[x["slot"]]
                    body = json.loads(req.wire_bytes())
                    part = body["contents"][0]["parts"][0]
                    data = json.loads(part["text"])
                    note = data.pop("saved_experience", None)
                    help_text = data["rules"].pop("amount_hint", None)
                    self.assertIs(bool(help_text), x["aid"])
                    variants.add((bool(help_text), bool(note)))
                    part["text"] = data
                    originals.add(trial.canonical(body))
                self.assertEqual(len(variants), 4)
                self.assertEqual(len(originals), 1)

    def test_old_is_not_always_a_loss(self):
        summary = summarize(self.plan, self.panel)
        self.assertFalse(summary["gate"])
        self.assertEqual(summary["joint"]["tied"], 24)
        for cell in summary["cells"]:
            self.assertEqual(cell["procedure"]["old"], 3)
            self.assertEqual(cell["facts"]["optimal"], 3)
            self.assertEqual(cell["costly_old"], 3 * int(cell["changed"]))
            self.assertEqual(cell["paid_gap"], cell["common_gap"])

    def test_gain_vs_failed_and_common_intersection(self):
        example = deepcopy(self.panel)
        for row in example["rows"]:
            if row["arm"] == "facts" and not row["aid"]:
                spec = design.job(self.plan["schedule"][row["owner"]-1], row)
                row["outcome"] = action(spec, "0"*17, "submitted")
        summary = summarize(self.plan, example)
        self.assertTrue(summary["gate"])
        self.assertEqual(summary["net_exact"], 24)
        self.assertEqual(summary["net_joint"], 24)
        for cell in summary["cells"]:
            self.assertEqual(cell["common"], 0)
            self.assertIsNone(cell["common_gap"])
            if not cell["aid"]:
                self.assertEqual(cell["costly_old"], 0)
                self.assertEqual(cell["facts"]["failure_work"], 204)
                self.assertEqual(cell["procedure"]["old_vs_failure"], 3)
                self.assertIsNone(cell["paid_gap"])

    def test_missing_or_wrong_decision(self):
        for field in ("width", "position", "aid", "arm"):
            damaged = deepcopy(self.panel)
            damaged["rows"][0][field] = None
            with self.assertRaises(ValueError):
                summarize(self.plan, damaged)
        damaged = deepcopy(self.panel)
        damaged["rows"].pop()
        with self.assertRaises(ValueError):
            summarize(self.plan, damaged)

    def test_no_admission(self):
        def blank(req):
            return fixture(req, "save_workflow", dict(workflow="")) if req.memory else trial.scripted(req)
        with TemporaryDirectory() as folder:
            panel, log = trial.execute(Path(folder)/"suite", self.plan, blank, self.bits)
        self.assertEqual(len(log), 9)
        scores = summarize(self.plan, panel)
        self.assertIsNone(scores["gate"])
        self.assertFalse(scores["estimate"])

    def test_one_admission_non_submission(self):
        first, *_ = self.plan["schedule"]
        allowed = set(first["acquisition"])

        def blocked(req):
            if req.slot in allowed or not req.memory and "historical_facts" not in req.content:
                return trial.scripted(req)
            return fixture(req, "save_workflow", dict(workflow=""))
        with TemporaryDirectory() as folder:
            data, log = trial.execute(Path(folder)/"suite", self.plan, blocked, self.bits)
        self.assertEqual(len(log), 41)
        scores = summarize(self.plan, data)
        self.assertEqual(scores["admissions"], 1)
        self.assertFalse(scores["gate"])
        for cell in scores["cells"]:
            self.assertEqual(cell["facts"]["absent"], 1)
            self.assertEqual(cell["procedure"]["absent"], 1)
            self.assertIsNone(cell["paid_gap"])

    def test_unknown_stops(self):
        calls = []

        def stop(req):
            calls.append(req.slot)
            if len(calls) == 2:
                raise OSError("unknown")
            return trial.scripted(req)
        with TemporaryDirectory() as folder:
            root = Path(folder)/"suite"
            with self.assertRaises(OSError):
                trial.execute(root, self.plan, stop, self.bits)
            with self.assertRaises(FileExistsError):
                trial.execute(root, self.plan, stop, self.bits)
            with self.assertRaises(ValueError):
                trial.execute(root, self.plan, stop, self.bits, workers=2)
        self.assertEqual(len(calls), 2)

    def test_physical_cap(self):
        calls = []
        f = trial.bounded_sender(lambda *args: calls.append(1))
        body = trial.api.submit("formal-0001", self.plan["schedule"][0]["old"][0]).wire_bytes()
        for _ in range(120):
            f("", body, "", "google")
        with self.assertRaises(RuntimeError):
            f("", body, "", "google")
        self.assertEqual(len(calls), 120)

    def test_replay_and_frozen_wires(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)/"suite"
            result = trial.execute(root, self.plan, trial.scripted, self.bits)
            self.assertEqual(result, trial.execute(root, self.plan, trial.scripted, self.bits, replay=True))
            (root/"locked.json").write_text("{}", encoding="utf8")
            with self.assertRaises(ValueError):
                trial.execute(root, self.plan, trial.scripted, self.bits, replay=True)
