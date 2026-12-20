"""The public path graph does not consume model text or private outcomes."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.build_reuse import canonical, digest
from rigidity_benchmark.reuse29_check import scripted
from rigidity_benchmark.reuse29_design import plan
from rigidity_benchmark.reuse29_figure import checked
from rigidity_benchmark.reuse29_public import _recount, derive, project, restore
from rigidity_benchmark.reuse29_trial import execute
from rigidity_benchmark.runner import load, save


def fixture(req):
    r = scripted(req)
    receipt = dict(status="completed", receipt_sha256=digest(req.slot.encode()),
                   usage=dict(input_tokens=30, output_tokens=10, reasoning_tokens=None))
    return replace(r, attempts=(receipt,))


class Reproduction(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        cls.pl = plan()
        report, audit = execute(cls.root/"suite", cls.pl, fixture, workers=4)
        pipes = [r["slot"] for r in report["rows"] if r["outcome"]["work"]]
        cls.data, cls.ledger = project(cls.pl, report, audit, pipes)
        for name, value in (("plan", cls.pl), ("actions", cls.data), ("model-decisions", cls.ledger)):
            save(cls.root/(name+".json"), value)
        cls.result = derive(cls.root, cls.root/"analysis")

    def test_figure_pairs(self):
        _, grid, registered, _ = checked(self.root)
        self.assertEqual(len(grid), 64)
        self.assertEqual(registered["facts_only"], 32)
        self.assertEqual(grid[1, 1, "facts"], (True, True))
        self.assertEqual(grid[1, 1, "note"], (True, False))

    def test_direct_and_minimal_rebuild(self):
        result = self.result
        self.assertEqual((result["paths"], result["net"], result["n"]), (192, 32, 32))
        self.assertEqual(result["two_sided_p"], 2**-31)
        stats = load(self.root/"analysis/strata.json")
        self.assertEqual(stats["joint"]["facts_only"], 32)
        self.assertEqual(stats["omit_owner"]["8"]["net"], 28)
        self.assertEqual(stats["kinds"]["critical"]["note"]["failed_zero_work"], 32)
        self.assertEqual(stats["all"]["facts"]["work"], 48*12288)
        self.assertEqual(stats["all"]["note"]["failed"], 48)
        self.assertEqual(stats["all"]["facts"]["equivalent"], 32)
        self.assertEqual(stats["all"]["facts"]["eligible_to_reuse"], 48)
        self.assertEqual(stats["all"]["facts"]["needs_pipe"], 48)
        self.assertNotIn(b"workflow", canonical(self.data))
        self.assertNotIn(b"historical_facts", canonical(self.data))

    def test_reverse_and_null(self):
        for both in (True, False):
            data = deepcopy(self.data)
            data["pipe_required"] = []
            cells = {}
            lookup = {r["slot"]: (g["owner"], r) for g in self.pl["schedule"] for r in g["sequence"]}
            for r in data["decisions"]:
                owner, item = lookup[r["slot"]]
                groups = cells.setdefault((owner, item["target"], item["width"], item["kind"]), {})
                groups[item["arm"]] = r
                if len(groups) == 2:
                    a, b = groups["facts"], groups["note"]
                    a["commands"], b["commands"] = b["commands"], b["commands"] if both else a["commands"]
                    groups.clear()
            _, stats, _ = restore(self.pl, data, self.ledger)
            self.assertEqual(stats["registered"]["net"], 0 if both else -32)
            self.assertEqual(stats["registered"]["two_sided_p"], 1 if both else 2**-31)

    def test_reject_unregistered_or_incomplete_data(self):
        for action in ("foreign", "extra", "alias", "reorder", "missing", "ledger"):
            data, ledger = deepcopy((self.data, self.ledger))
            cmd = data["decisions"]
            if action == "foreign":
                cmd[-1]["other"] = "text"
            elif action == "extra":
                cmd.append(cmd[-1])
            elif action == "alias":
                cmd[0]["commands"] = ["read outside", "publish"]
            elif action == "reorder":
                cmd[:2] = reversed(cmd[:2])
            elif action == "missing":
                cmd.pop()
            else:
                ledger[-1]["physical_attempts"] = ledger[0]["physical_attempts"]
            with self.assertRaises(ValueError, msg=action):
                restore(self.pl, data, ledger)

    def test_separate_recount_and_failed_work(self):
        rows, stats, _ = restore(self.pl, self.data, self.ledger)
        with self.assertRaises(ValueError):
            _recount(self.pl, rows, dict(stats["registered"], net=0))
        row = next(r for r in rows if r["kind"] == "critical" and r["arm"] == "facts")
        row["commands"][0] = "reset"
        with self.assertRaises(ValueError):
            _recount(self.pl, rows, stats["registered"])
