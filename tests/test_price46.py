"""Negative controls for assignment, censoring, input isolation, and crossover signs."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.price44_request import execute_plan
from rigidity_benchmark.price46_design import STUDY, blocks, counterpart, prior, task
from rigidity_benchmark.price46_score import summarize
from rigidity_benchmark.price46_trial import execute, freeze, qualify, scripted
from rigidity_benchmark.rollup43_check import fixture


class ExchangeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = Path(__file__).resolve().parents[1]/"research/benchmark-results"/STUDY
        cls.plan = json.loads((base/"plan.json").read_bytes())
        cls.pool = blocks()
        cls.schedule = {g["owner"]: g for g in cls.plan["schedule"]}
        with TemporaryDirectory() as tmp:
            cls.report, cls.audit = execute(Path(tmp), cls.plan, scripted, workers=2)

    def replace(self, row, arm):
        g = self.schedule[row["owner"]]
        b = self.pool[g["owner"]-1]
        spec = task(b, g, item=row)
        row["outcome"] = execute_plan(spec, prior(b, g, arm), "submitted")

    def test_scripted_replay(self):
        self.assertEqual(157, qualify(self.plan)["checkpoints"])

    def test_retaining_both_plans_gives_positive_sign_in_both_regimes(self):
        score = summarize(self.plan, self.report)
        self.assertEqual(36, score["registered"]["net"])
        self.assertEqual(2/2**36, score["registered"]["two_sided_p"])
        for c in score["comparisons"]:
            if c["width"] == 1:
                self.assertIsNone(c["primary"])
                self.assertFalse(c["outcomes"]["b"]["delivered"])
            else:
                self.assertEqual(12, c["outcomes"][c["costly"]]["regret"])

    def test_reverse_signal_is_kept(self):
        report = deepcopy(self.report)
        for row in report["rows"]:
            if row["arm"] != "off":
                self.replace(row, counterpart(row["arm"]))
        result = summarize(self.plan, report)["registered"]
        self.assertEqual(-36, result["net"])

    def test_inherently_salient_solution_is_a_null(self):
        report = deepcopy(self.report)
        for row in report["rows"]:
            self.replace(row, "a")
        result = summarize(self.plan, report)["registered"]
        self.assertEqual(0, result["net"])
        self.assertEqual(1, result["two_sided_p"])

    def test_non_delivery_is_a_nonhit(self):
        report = deepcopy(self.report)
        for row in report["rows"]:
            row["outcome"] = execute_plan({}, None, "blocked")
        result = summarize(self.plan, report)
        self.assertEqual(36, result["registered"]["zero"])
        self.assertIsNone(result["comparisons"][0]["outcomes"]["off"]["regret"])

    def test_invalid_writer_excludes_both(self):
        first = self.plan["schedule"][0]["writers"][0]["slots"][-1]

        def invalid(req):
            if req.slot == first:
                return fixture(req, "save_workflow", {"workflow": ""})
            return scripted(req)

        with TemporaryDirectory() as tmp:
            report, audit = execute(Path(tmp), self.plan, invalid)
        self.assertEqual(156, len(audit))
        self.assertFalse(report["enrollment"][0]["admitted"])
        self.assertEqual(30, summarize(self.plan, report)["registered"]["scenes"])

    def test_neither_advice_nor_admission_uses_note_content(self):
        histories = deepcopy(self.report["histories"])
        for h in histories:
            h["note"] = "Use the current table."
        requests, pin = freeze(self.plan, self.pool, histories)
        self.assertEqual(48, len(pin["triples"]))
        self.assertEqual(144, len(requests))

    def test_frozen_triples_and_off_isolation(self):
        requests, pin = freeze(self.plan, self.pool, self.report["histories"])
        for t in pin["triples"].values():
            self.assertEqual(1, len(set(t.values())))
        for row in self.report["rows"]:
            g = self.schedule[row["owner"]]
            req = requests[row["slot"]]
            self.assertNotIn("previous_receipt", req.content)
            if row["arm"] == "off":
                self.assertNotIn("saved_experience", req.content)
            else:
                self.assertEqual(prior(self.pool[g["owner"]-1], g, row["arm"]), req.content["saved_experience"])

    def test_missing_or_corrupt_decisions_cannot_pass(self):
        for action in ("missing", "label", "cost", "admission", "writer", "duplicate"):
            with self.subTest(action=action), self.assertRaises(ValueError):
                r = deepcopy(self.report)
                if action == "missing":
                    r["rows"].pop()
                elif action == "label":
                    r["rows"][0]["arm"] = "unplanned"
                elif action == "cost":
                    r["rows"][0]["outcome"]["cost"] += 1
                elif action == "admission":
                    r["enrollment"][0]["admitted"] = False
                elif action == "writer":
                    r["histories"].reverse()
                else:
                    r["rows"].append(r["rows"][0])
                summarize(self.plan, r)

    def test_unresolved_transport_halts(self):
        seen = []

        def stop(req):
            seen.append(req.slot)
            raise TimeoutError

        with TemporaryDirectory() as tmp, self.assertRaises(TimeoutError):
            execute(Path(tmp), self.plan, stop)
        self.assertEqual(1, len(seen))
