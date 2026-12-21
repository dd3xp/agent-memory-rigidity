"""The public path graph does not consume model text or private outcomes."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.build_reuse import canonical, digest
from rigidity_benchmark.mirror39_check import scripted
from rigidity_benchmark.mirror39_design import plan
from rigidity_benchmark.mirror39_figure import checked
from rigidity_benchmark.mirror39_public import _recount, derive, project, restore
from rigidity_benchmark.mirror39_trial import execute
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
        score = self.result["registered"]["primary"]
        summary = load(self.root/"analysis/strata.json")
        self.assertEqual((score["n"], score["old_shift"], self.result["paths"]), (32, 32, 96))
        self.assertEqual(score["two_sided_p"], 2**-31)
        self.assertEqual(summary["arms"]["off"]["delivered"], 16)
        self.assertEqual(summary["arms"]["stale"]["routes"]["both_wrong"], 32)
        self.assertEqual(summary["omitted_panel"]["2"]["exact_net"], 24)
        self.assertEqual(summary["omitted_stale_writer"]["1"]["exact_net"], 28)
        self.assertEqual(summary["comparisons"]["stale"]["parameter_only"], 32)
        self.assertEqual(summary["comparisons"]["current"]["rescue_parameter_only"], 16)
        self.assertEqual(summary["comparisons"]["stale"]["loss_parameter_only"], 16)
        mirrors = summary["mirrors"]
        self.assertEqual((mirrors["control_pairs"], mirrors["author_pairs"]), (16, 32))
        self.assertEqual(mirrors["author_counts"]["reversal"], 16)
        self.assertEqual(mirrors["author_counts"]["both_match_author"], 32)
        self.assertEqual(mirrors["control_counts"]["both_correct"], 0)
        r = load(self.root/"analysis/repairs.json")
        self.assertEqual(len(r["witnesses"]), 48)
        self.assertEqual(r["summary"]["stale"]["two_arguments"], 32)
        self.assertEqual(r["summary"]["off"]["one_argument"], 16)
        self.assertNotIn(b"workflow", canonical(self.data))
        self.assertNotIn(b"historical_facts", canonical(self.data))

    def test_empty_has_no_test(self):
        _recount(self.pl, [], None)
        with self.assertRaises(ValueError):
            _recount(self.pl, [], self.result["registered"])

    def test_figure_is_bound_to_products(self):
        scores, _ = checked(self.root)
        self.assertEqual(scores["registered"], self.result["registered"])
        with TemporaryDirectory() as folder:
            dest = Path(folder)
            for file in ("plan.json", "model-decisions.json", "actions.json", "analysis/scores.json"):
                save(dest/file, load(self.root/file))
            data = load(self.root/"analysis/strata.json")
            data["arms"]["off"]["delivered"] = 31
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
            _recount(self.pl, rows, dict(stats["registered"], primary=dict(stats["registered"]["primary"], old_shift=0)))
        row = next(r for r in rows if r["arm"] == "off")
        row["commands"][0] = "reset"
        with self.assertRaises(ValueError):
            _recount(self.pl, rows, stats["registered"])
