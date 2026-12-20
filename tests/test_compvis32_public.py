"""The public path graph does not consume model text or private outcomes."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.build_reuse import canonical, digest
from rigidity_benchmark.compvis32_check import scripted
from rigidity_benchmark.compvis32_design import plan
from rigidity_benchmark.compvis32_figure import checked
from rigidity_benchmark.compvis32_public import _recount, derive, project, restore
from rigidity_benchmark.compvis32_trial import execute
from rigidity_benchmark.compvis32_mirrors import pattern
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
        score, summary, _ = checked(self.root)
        self.assertEqual((score["units"], score["net"], self.result["paths"]), (32, 32, 192))
        self.assertEqual(score["two_sided_p"], 2**-31)
        self.assertEqual(score["histogram"]["1"], 32)
        self.assertEqual(summary["cells"]["off_withheld"]["delivered"], 32)
        self.assertEqual(summary["cells"]["stale_withheld"]["routes"]["opposite"], 32)
        self.assertEqual(summary["omitted_panel"]["2"]["net"], 24)
        self.assertEqual(summary["display"]["off"]["same_route_edit"], 32)
        self.assertEqual(summary["history"]["withheld"]["off_to_stale"]["lost"], 32)
        self.assertEqual(summary["history"]["shown"]["off_to_current"]["rescued"], 32)
        r = load(self.root/"analysis/repairs.json")
        self.assertEqual(len(r["witnesses"]), 96)
        for arm in ("off_shown", "stale_shown", "stale_withheld"):
            self.assertEqual(r["summary"][arm]["one_argument"], 32)
            self.assertEqual(r["summary"][arm]["repairable_work"], 32*12288)
        self.assertNotIn(b"workflow", canonical(self.data))
        self.assertNotIn(b"historical_facts", canonical(self.data))

    def test_same_order_can_be_one_success_and_one_competitor(self):
        x = dict(target=2, incumbent=0, submitted=2, route="target")
        y = dict(target=3, incumbent=1, submitted=2, route="opposite")
        self.assertEqual(pattern(x, y), "constant")
        self.assertEqual(pattern(x, dict(y, route="direct")), "direct")
        self.assertEqual(pattern(x, dict(y, route="absent", submitted=None)), "absent")
        with self.assertRaises(ValueError):
            pattern(x, x)
        mirrored = load(self.root/"analysis/mirrors.json")
        self.assertEqual(mirrored["counts"]["no_note_shown"]["twice_repeat"], 16)
        self.assertEqual(mirrored["counts"]["no_note_withheld"]["twice_target"], 16)
        self.assertEqual(mirrored["counts"]["same_author_shown"]["fixed_origin"], 0)
        self.assertEqual(len(mirrored["records"]), 48)

    def test_no_cross_display_pairing_of_same_writer(self):
        _, summary, _ = checked(self.root)
        for display in ("shown", "withheld"):
            table = summary["same_note"][display]
            self.assertEqual(table["writer_file_sets"], 32)
            self.assertEqual(table["strict_help_then_harm"], 0)
            self.assertEqual(table["strict_harm_then_help"], 0)
            self.assertEqual(table["gain_table"]["1"]["0"], 32 if display == "shown" else 0)
            self.assertEqual(table["gain_table"]["0"]["-1"], 0 if display == "shown" else 32)

    def test_power_and_order_of_display_blocks(self):
        score, summary, _ = checked(self.root)
        self.assertEqual(summary["contrasts"]["shown_excess"], 0)
        self.assertEqual(summary["contrasts"]["withheld_excess"], 32)
        self.assertEqual({r["d"] for r in summary["worlds"]}, {1})
        self.assertEqual(sum(d["net"] for d in summary["strata"]["first_block"].values()), score["net"])
        self.assertEqual(summary["same_note"]["shown"]["strict_help_then_harm"], 0)
        self.assertEqual(summary["contrasts"]["arms"]["off"]["competitor_withheld"], 0)

    def test_histogram_and_reference_rejection(self):
        rows, stats, _ = restore(self.pl, self.data, self.ledger)
        with self.assertRaises(ValueError):
            _recount(self.pl, rows, dict(stats["registered"], two_sided_p=0))
        with self.assertRaises(ValueError):
            _recount(self.pl, rows, dict(stats["registered"], histogram={"1": 32}))
        with self.assertRaises(ValueError):
            _recount(self.pl, rows[:-1], stats["registered"])
        with self.assertRaises(ValueError):
            _recount(self.pl, rows+rows[:1], stats["registered"])

    def test_exact_tail_weights_the_two_unit_block(self):
        from rigidity_benchmark.diversity_state import sites
        from rigidity_benchmark.selective_graph import Graph
        from rigidity_benchmark.split_control import edit_mask
        from rigidity_benchmark.split_release import PAIRS

        rows = restore(self.pl, self.data, self.ledger)[0][:18]
        # Three directed goals. The first has opposite excess on the two
        # displays, the second a smaller reverse effect and the third +1.
        for k, row in enumerate(rows):
            if k >= 12 or row["arm"] == "current":
                continue
            shown, i = row["visible"], row["incumbent"]
            choose_j = ((k < 6 and (row["arm"] == "off") == shown)
                        or (k >= 6 and row["arm"] == "stale" and shown))
            old, goal = PAIRS[i], PAIRS[row["target"]]
            menu = sites(row["menu_seed"], row["width"], row["rotation"])
            g = Graph(menu, old, edit_mask(old, goal))
            command = row["commands"]
            command[-2] = " ".join((command[-2].split()[0], *PAIRS[i ^ 3 if choose_j else i]))
            row["outcome"] = g.evaluate("execute", command)
            g.distance.cache_clear()
        expected = dict(units=3, net=2, nonzero=3, two_sided_p=.75, mean=2/3,
                        histogram={"-2": 0, "-1": 1, "0": 0, "1": 1, "2": 1})
        _recount(self.pl, rows, expected)
        with self.assertRaises(ValueError):
            _recount(self.pl, rows, dict(expected, two_sided_p=1.0))

    def test_figures_cannot_use_stale_counts(self):
        with TemporaryDirectory() as folder:
            dest = Path(folder)
            for file in ("plan.json", "model-decisions.json", "actions.json", "analysis/scores.json"):
                save(dest/file, load(self.root/file))
            data = load(self.root/"analysis/strata.json")
            data["registered"]["net"] = -32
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
