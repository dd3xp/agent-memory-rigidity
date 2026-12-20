from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.build_reuse import canonical
from rigidity_benchmark.repair_access_design import make_plan, reconstruct, SITES, STUDY
from rigidity_benchmark.repair_access_public import decode, encode, project, reconstruct_rows
from rigidity_benchmark.repair_access_report import derive, paired_inputs, table_summary, load_rows
from rigidity_benchmark.repair_access_score import replay
from rigidity_benchmark.repair_access_trial import execute
from rigidity_benchmark.runner import load, save

if __package__:
    from .test_repair_access import PARENT, change_workspace, controlled, fixture_inputs, simulate
else:
    from test_repair_access import PARENT, change_workspace, controlled, fixture_inputs, simulate


def scripted(req):
    i = int(req.slot[-4:]) % 6
    if i == 0:
        return change_workspace(req)
    if i == 1:
        return change_workspace(req, correct=False)
    if i == 2:
        return simulate(req, "inspect_catalog", {})
    if i == 3:
        return simulate(req, "execute", {"actions": ["reset", "read forbidden_marker/0", "publish"]})
    return controlled(req)


class PublicRepairAccess(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.sites = reconstruct(PARENT, Path(tmp.name)/"worlds")
        cls.notes = fixture_inputs(cls.sites)
        cls.plan = make_plan(cls.sites)
        report, audit = execute(Path(tmp.name)/"suite", cls.sites, cls.plan, cls.notes, scripted, workers=2)
        cls.private = replay(cls.sites, cls.plan, report, audit)
        cls.public, cls.calls = project(cls.plan, report, audit)

    def test_replay_without_hidden_text(self):
        text = canonical(self.public)
        self.assertNotIn(b"forbidden_marker", text)
        self.assertNotIn(b"Scripted test note", text)
        self.assertNotIn(b"observed_packet", text)
        rows, _ = reconstruct_rows(self.sites, self.plan, self.public, self.calls)
        self.assertEqual(rows, self.private)
        self.assertEqual(paired_inputs(self.calls, "keep")["unknown"], SITES)

    def test_tampered_cost_command_or_order(self):
        bad = deepcopy(self.public)
        bad["records"][0]["codes"] = [1, 1, 1]
        with self.assertRaises(ValueError):
            reconstruct_rows(self.sites, self.plan, bad, self.calls)
        wrong = deepcopy(self.calls)
        wrong[0]["physical_attempts"].append({"usage": {"input_tokens": 999}})
        with self.assertRaises(ValueError):
            reconstruct_rows(self.sites, self.plan, self.public, wrong)
        with self.assertRaises(ValueError):
            reconstruct_rows(self.sites, self.plan, self.public, self.calls[::-1])

    def test_distinguish_types_of_missing_action(self):
        self.assertEqual(encode({"tool": "inspect_catalog"}), [])
        self.assertIsNone(encode(None))
        self.assertEqual(encode({"tool": "execute", "actions": [["unknown"]]}), [0])
        for invalid in ([-1], [False], [800], [0]*21, "text"):
            with self.assertRaises(ValueError):
                decode(invalid)

    def test_full_synthetic_analysis(self):
        # Rebuild the public fixture with a test-only note fingerprint at each parent.
        # The observed traces must be reconstructed from the finite codes, including
        # actions after an illegal read. Never use a research run in a model test.
        from unittest.mock import patch

        original = reconstruct
        def fixture(*args):
            data = original(*args)
            fixture_inputs(data)
            return data

        with TemporaryDirectory() as tmp, patch("rigidity_benchmark.repair_access_report.reconstruct", fixture):
            stage = Path(tmp)
            save(stage/"plan.json", self.plan)
            save(stage/"result.json", self.public)
            save(stage/"model-decisions.json", self.calls)
            derive(PARENT, stage, stage/"analysis")
            rows = load_rows(stage/"analysis/sites.csv")
            self.assertEqual(len(rows), SITES)
            stats = load(stage/"analysis/summary.json")
            self.assertEqual(stats["study"], STUDY)
            self.assertEqual(len(stats["omit_block"]), 6)
            self.assertEqual(len(stats["by_history"]), 11)
            self.assertEqual(stats, table_summary(rows))
            for note in ("keep", "withdraw"):
                change = stats["local_minus_open"][note]
                self.assertEqual(change["net"], stats["decomposition"][note]["actual_difference"])
                self.assertEqual(sum(change[k] for k in ("left_only", "right_only", "both", "neither")), 54)

    def test_graphic_matches_exact_public_counts(self):
        from importlib.util import find_spec

        if find_spec("matplotlib") is None:
            self.skipTest("Optional plotting dependency")
        from rigidity_benchmark.repair_access_figure import render
        from rigidity_benchmark.repair_access_report import decisions, write_csv, FIELDS, ARMS
        from research.build_reuse import digest

        rows, report = reconstruct_rows(self.sites, self.plan, self.public, self.calls)
        long = list(decisions(self.plan, report, rows))
        flat = [{k: r[k] for k in FIELDS} | {a+"_"+m: v for a in ARMS for m, v in r[a].items()}
                for r in rows]
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            save(root/"summary.json", table_summary(rows))
            save(root/"usage.json", {})
            write_csv(root/"sites.csv", flat)
            write_csv(root/"decisions.csv", long)
            save(root/"manifest.json", dict(study=STUDY,
                 outputs={f.name: digest(f.read_bytes()) for f in root.iterdir()}))
            render(root, root/"figures")
            for extension in ("pdf", "png"):
                self.assertGreater((root/"figures"/("repair-access."+extension)).stat().st_size, 1000)
            with (root/"sites.csv").open("a") as f:
                f.write("extra record")
            with self.assertRaises(ValueError):
                render(root, root/"changed")
