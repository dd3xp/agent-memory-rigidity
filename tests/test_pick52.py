"""Checks with manufactured replies, no paid traffic or recorded model output."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import pick52_trial as t
from rigidity_benchmark import pick52_score as score
from rigidity_benchmark import pick52_design as d
from rigidity_benchmark import pick52_request as api


class PickTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = d.build("e"*64)
        cls.coins = [0, 1]*30
        cls.g = cls.plan["schedule"][0]
        cls.first = api.submit("first", cls.g["old"][0], [])
        with TemporaryDirectory() as tmp:
            cls.report, cls.audit = t.execute(Path(tmp)/"suite", cls.plan, t.scripted, cls.coins)

    def test_scripted(self):
        result = t.qualify(self.plan)
        self.assertEqual(result["graph_reconstructions"], 120)
        self.assertEqual(result["scripted_slots"], 129)

    def test_separation(self):
        requests, pin = t.freeze(self.plan, self.report["histories"], self.coins)
        self.assertEqual(60, pin["jobs"])
        inv, _ = t.freeze(self.plan, self.report["histories"], [1-x for x in self.coins])
        for s, req in requests.items():
            self.assertNotEqual(req.wire_bytes(), inv[s].wire_bytes())
            for r in (req, inv[s]):
                self.assertEqual(2, len(r.content["history"]))
            fields = ("job", "rules", "history")
            self.assertTrue(all(req.content[k] == inv[s].content[k] for k in fields))

    def test_no_admissions(self):
        def skip(r):
            if r.memory:
                return t.fixture(r, "save_workflow", {"workflow": ""})
            return t.scripted(r)
        with TemporaryDirectory() as tmp:
            report, calls = t.execute(Path(tmp)/"suite", self.plan, skip, self.coins)
        self.assertEqual(9, len(calls))
        self.assertFalse(score.summarize(self.plan, report)["estimate"])

    def test_one_missed_history(self):
        entries = deepcopy(self.report["histories"])
        miss = dict(accepted=False, status="invalid", choices=None, error=None, cost=0)
        entries[0]["practice"] = [miss, miss]
        requests, pin = t.freeze(self.plan, entries, self.coins)
        self.assertEqual(80, len(requests))
        self.assertFalse(pin["enrollment"][0]["admitted"])

    def test_forged_inputs(self):
        for key in ("cost", "error", "accepted"):
            report = deepcopy(self.report)
            report["rows"][4]["outcome"][key] = 10000
            with self.assertRaises(ValueError):
                score.panels(self.plan, report)
        report = deepcopy(self.report)
        report["rows"].reverse()
        with self.assertRaises(ValueError):
            score.panels(self.plan, report)

    def test_multiple_calls_and_bad_args(self):
        pick = d.encode(self.g, d.OLD)
        extra = [dict(functionCall=dict(name="submit_order", args=pick))]
        for name, a, extras in (("submit_order", pick, extra), ("other", pick, []),
                                ("submit_order", dict(pick, A="ab"), [])):
            result = t.decide(lambda r: t.fixture(r, name, a, extras), self.first, [])
            self.assertIsNone(result["choices"])
            self.assertEqual(1, score.verify(self.g, self.g["old"][0], result, 1)["absent"])

    def test_no_unobserved_retry(self):
        events = []
        guarded = t.bounded_sender(lambda *args: events.append(1))
        for i in range(d.ATTEMPT_CAP):
            guarded("", self.first.wire_bytes(), "", "google")
        with self.assertRaises(RuntimeError):
            guarded("", self.first.wire_bytes(), "", "google")
        self.assertEqual(d.ATTEMPT_CAP, len(events))

    def test_gate_and_price(self):
        result = score.summarize(self.plan, self.report)
        self.assertEqual((24, 24), (result["matched"], result["matched_denominator"]))
        self.assertFalse(result["gate"])
        for c in result["cells"]:
            costly = c["procedure"]["old_vs_cheaper"]
            self.assertEqual(costly, 3 if c["changed"] and c["width"] > 1 else 0)
            self.assertEqual(12*costly, c["paid_gap"])
        self.assertEqual(0, sum(s["numerator"] for s in result["slopes"]))

    def test_both_reach(self):
        report = deepcopy(self.report)
        for i in range(0, len(report["rows"]), 2):
            pair = {r["arm"]: r for r in report["rows"][i:i+2]}
            pair["procedure"]["outcome"] = deepcopy(pair["facts"]["outcome"])
        self.assertTrue(score.summarize(self.plan, report)["gate"])

    def test_replay_pin(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)/"suite"
            t.execute(folder, self.plan, t.scripted, self.coins)
            (folder/"locked.json").write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "Checkpoint"):
                t.execute(folder, self.plan, t.scripted, self.coins, replay=True)
