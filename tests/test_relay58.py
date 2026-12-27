"""Checks for preregistered direction, assigned-state isolation and fail-closed boundaries."""

from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import relay58_design as d
from rigidity_benchmark import relay58_score as s
from rigidity_benchmark import relay58_trial as t
from rigidity_benchmark.rollup43_check import fixture


def choices(views, axis=0, stable=False, reverse=False, histories=4, fail=False):
    for j, (block, panel) in enumerate(views):
        for k, pair in panel.items():
            if k[2] == 1:
                continue
            positive = j < histories and k[axis] == (40, 8)[axis]
            for arm in d.ARMS:
                exposed = (arm == "procedure") != reverse
                discordant = int(positive and exposed)
                old = discordant if k[3] else (discordant if stable else 1)
                pair[arm].update(old=old, vs_cheaper=discordant*int(k[3]),
                                 paid_old=discordant*int(k[3] and not fail))


class BalancedDecisions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = d.build("9"*64)
        with TemporaryDirectory() as path:
            folder = Path(path)/"suite"
            cls.report, cls.audit = t.execute(folder, cls.plan, t.scripted, [1]*40)
            cls.pin = json.loads((folder/"locked.json").read_bytes())
        cls.base = s.panels(cls.plan, cls.report)[1]

    def test_assigned_is_one_decision(self):
        self.assertEqual(len(self.audit), 164)
        self.assertEqual(sum(x["stage"] == "assigned" for x in self.audit), 16)
        self.assertEqual(len(self.pin["hashes"]), 144)
        self.assertEqual(sum(map(len, self.pin["hashes"].values())), 4*(16*48+4))
        for row in self.report["rows"]:
            self.assertEqual(row["arm"], "facts" if row["position"] == 0 else "procedure")
            if row["assigned"]:
                o = row["outcome"]
                self.assertIsNone(o["first"])
                self.assertEqual(o["events"][0][0], "assigned")
                self.assertEqual((o["work"], o["delivered"]), (6, True))
                self.assertIsNone(row["follow"])

    def test_exact_prior_repair_distinguished_from_other_errors(self):
        group = self.plan["schedule"][0]
        r = next(r for r in group["sequence"] if r["assigned"] and r["changed"])
        prior = d.repairs(group["practice"][0], group["old"])
        for fix, stale, bad, missing in ((prior[::-1], 1, 0, 0), (prior[:2], 0, 0, 0),
                                         ("AA", 0, 1, 0), (None, 0, 0, 1)):
            action = dict(action="correct", boxes=fix) if fix is not None else None
            m = s.measure(group, r, s.assigned_trace(r, action))
            self.assertEqual((m["stale"], m["invalid_fix"], m["missing_fix"]), (stale, bad, missing))
            self.assertEqual((m["old"], m["missing_dispatch"], m["delivered"]), (0, 0, 0))

    def test_assignment_not_a_dispatch(self):
        forged = deepcopy(self.report)
        row = next(r for r in forged["rows"] if r["assigned"])
        row["outcome"]["first"] = dict(action="dispatch", relay=row["outcome"]["relay"])
        with self.assertRaises(ValueError):
            s.summarize(self.plan, forged)

    def test_missing_and_expensive_decisions(self):
        group = self.plan["schedule"][0]
        row = next(r for r in group["sequence"] if r["changed"] and not r["assigned"])
        relay = next(k for k, v in row["routes"].items() if len(d.repairs(row, v)) == 6)
        o = s.trace(row, dict(action="dispatch", relay=relay))
        m = s.measure(group, row, o)
        self.assertEqual((m["expensive"], m["old"], m["regret"], m["failed_work"]), (1, 0, 4, 2))
        for first in (None, dict(action="dispatch", relay="R00")):
            r = s.measure(group, row, s.trace(row, first))
            self.assertEqual((r["valid"], r["old"], r["failed_work"]), (0, 0, 0))

    def test_no_admission(self):
        def decline(req):
            return fixture(req, "save_workflow", dict(workflow="")) if req.memory else t.scripted(req)
        with TemporaryDirectory() as path:
            report, audit = t.execute(Path(path)/"suite", self.plan, decline, [0]*40)
        self.assertEqual(len(audit), 20)
        self.assertFalse(s.summarize(self.plan, report)["estimate"])
        self.assertEqual(report["rows"], [])

    def test_separate_quantity_signals(self):
        for i in (0, 1):
            views = deepcopy(self.base)
            choices(views, axis=i, fail=True)
            results = s.compare(views)
            self.assertTrue(results[i]["forward"])
            self.assertFalse(results[1-i]["forward"])
            self.assertEqual(results[i]["changed"]["paid_old"]["numerator"], 0)
            self.assertEqual(results[i]["changed"]["old"]["numerator"], 8)

    def test_adjustment_completeness_and_replication(self):
        for opts in (dict(reverse=True), dict(stable=True), dict(histories=2)):
            views = deepcopy(self.base)
            choices(views, **opts)
            self.assertFalse(any(q["forward"] for q in s.compare(views)))
        views = deepcopy(self.base)
        choices(views, histories=3)
        self.assertTrue(s.compare(views)[0]["forward"])
        self.assertFalse(s.compare(views[:3])[0]["forward"])
        views[0][1][16, 1, 47, False]["facts"]["valid"] = 0
        self.assertFalse(s.compare(views)[0]["forward"])

    def test_discordance_requires_cheaper_peer(self):
        views = deepcopy(self.base)
        choices(views)
        for _, panel in views:
            for pair in panel.values():
                pair["procedure"]["vs_cheaper"] = 0
        self.assertFalse(s.compare(views)[0]["forward"])

    def test_cap(self):
        req = t.api.decide("formal-0001", d.material(self.plan["schedule"][0]["practice"][0]), [])
        sent = []
        sender = t.bounded_sender(lambda *args: sent.append(1))
        for _ in range(d.ATTEMPT_CAP):
            sender(None, req.wire_bytes(), None, "google")
        with self.assertRaises(ValueError):
            sender(None, req.wire_bytes(), None, "google")
        self.assertEqual(len(sent), 174)
