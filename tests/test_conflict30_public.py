"""The public path graph does not consume model text or private outcomes."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.build_reuse import canonical, digest
from rigidity_benchmark.conflict30_check import scripted
from rigidity_benchmark.conflict30_design import plan
from rigidity_benchmark.conflict30_figure import checked
from rigidity_benchmark.conflict30_public import _recount, derive, project, restore
from rigidity_benchmark.conflict30_measures import receipts, signed
from rigidity_benchmark.conflict30_trial import execute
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

    def test_paths_and_equal_cost_edits(self):
        score, summary = checked(self.root)
        self.assertEqual((score["n"], score["net"], self.result["paths"]), (64, 64, 192))
        self.assertEqual(score["two_sided_p"], 2**-63)
        self.assertEqual(summary["arms"]["off"]["delivered"], 64)
        self.assertEqual(summary["arms"]["contrary"]["routes"]["opposite"], 64)
        self.assertEqual(summary["omitted_panel"]["2"]["net"], 48)
        self.assertEqual(summary["transitions"]["aligned_to_contrary"]["matrix"]["repeat"]["opposite"], 64)
        self.assertEqual(summary["transitions"]["off_to_aligned"]["lost"], 64)
        r = load(self.root/"analysis/repairs.json")
        self.assertEqual(len(r["witnesses"]), 128)
        for arm in ("aligned", "contrary"):
            self.assertEqual(r["summary"][arm]["one_argument"], 64)
            self.assertEqual(r["summary"][arm]["repairable_work"], 64*12288)
        self.assertNotIn(b"workflow", canonical(self.data))
        self.assertNotIn(b"historical_facts", canonical(self.data))

    def test_fixed_side_cancels_and_direct_is_separate(self):
        def pair(left, right):
            def unit(side, value):
                return {"off": dict(writer=None, route=value),
                        "aligned": dict(writer=side, route=value),
                        "contrary": dict(writer=1-side, route=value)}
            return receipts({0: {"east": unit(1, left), "west": unit(0, right)}})["off"]
        self.assertEqual(pair("repeat", "opposite")["rebuilt_only_net"], 0)
        self.assertEqual(pair("direct", "repeat")["rebuilt_only_net"], 1)
        self.assertEqual(pair("direct", "repeat")["direct_included_net"], 2)
        self.assertEqual(signed([2, 2, -1, 0])["two_sided_p"], .5)
        self.assertEqual(signed([0, 0])["two_sided_p"], 1.)
        self.assertIsNone(signed([])["two_sided_p"])

    def test_figures_cannot_use_stale_counts(self):
        with TemporaryDirectory() as folder:
            dest = Path(folder)
            for file in ("plan.json", "model-decisions.json", "actions.json", "analysis/scores.json"):
                save(dest/file, load(self.root/file))
            data = load(self.root/"analysis/strata.json")
            data["all"]["net"] = -64
            save(dest/"analysis/strata.json", data)
            with self.assertRaisesRegex(ValueError, "disagree"):
                checked(dest)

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
        row = next(r for r in rows if r["arm"] == "off")
        row["commands"][0] = "reset"
        with self.assertRaises(ValueError):
            _recount(self.pl, rows, stats["registered"])
