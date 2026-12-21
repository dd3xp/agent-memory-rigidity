"""Exercise both directions of the blind negative control without API calls."""
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark.blind_repair import SIDES, aggregate, contrast, rewrite, witness
from rigidity_benchmark.mirror_correction import Mirror, settings, stage
from rigidity_benchmark.receipt_conflict_control import files, products
from rigidity_benchmark.selective_graph import Graph, METHODS
from rigidity_benchmark.split_control import edit_mask
from rigidity_benchmark.split_release import PAIRS


class BlindRepair(TestCase):
    def test_two_single_edits(self):
        for i, method in product(range(4), METHODS):
            batch = ["reset", "read w0/0", "read w0/1", " ".join((method, *PAIRS[i])), "publish"]
            before = batch[:]
            after = [rewrite(batch, i, k) for k in ("east", "west")]
            self.assertEqual(batch, before)
            self.assertEqual([r[-2].split()[1:] for r in after],
                             [list(PAIRS[i ^ 2]), list(PAIRS[i ^ 1])])
            for result in after:
                self.assertEqual(result[:-2], before[:-2])
                self.assertEqual(result[-2].split()[0], method)
                self.assertEqual(result[-1], "publish")
            self.assertEqual(rewrite(batch, None, "east"), before)

    def test_no_direct_or_nonfinal_edits(self):
        expr = ["materialize " + " ".join(pair) for pair in PAIRS]
        for commands in (None, ["publish"], [expr[0]], [expr[0], expr[1], "publish"],
                         [expr[0], "reset", "publish"], ["read w0/0", "publish"]):
            for side in SIDES:
                self.assertEqual(rewrite(commands, 0, side), commands)
        with self.assertRaises(ValueError):
            rewrite([expr[0], "publish"], 0, "target")

    def test_direction_is_used_even_when_wrong(self):
        with TemporaryDirectory() as tmp:
            rows = []
            for side in range(2):
                scene = Mirror(0, 1, side)
                base, layout = files(Path(tmp)/str(side), scene, *settings(511404, 0))
                task = stage(base, scene)
                i, t = scene.incumbent, scene.target
                site = next(iter(layout))
                method = layout[site][0]
                commands = [f"read {site}/0", f"read {site}/1",
                            " ".join((method, *PAIRS[i])), "publish"]
                g = Graph(layout, PAIRS[i], edit_mask(PAIRS[i], PAIRS[t]))
                row = dict(commands=commands, target=t, incumbent=i, slot=str(side), width=1,
                           arm="off", outcome=g.evaluate("execute", commands))
                result = witness(task, layout, products(base, t), row)
                rows.append(dict(result, writer_goal=None))
                dead = commands[-2:]
                failed = dict(row, commands=dead, outcome=g.evaluate("execute", dead))
                witness_dead = witness(task, layout, products(base, t), failed)
                self.assertTrue(witness_dead["blocked_edit"])
                self.assertIsNone(witness_dead["east"])
                self.assertIsNone(witness_dead["west"])
                self.assertEqual(witness_dead["work"], 0)
                self.assertEqual(result["route"], "repeat")
                with self.assertRaises(ValueError):
                    witness(task, layout, products(base, t), dict(row, visible=False))
                g.distance.cache_clear()
            outcome = aggregate(rows)
            self.assertEqual(outcome["duplicate_work"], 24576)
            self.assertEqual(outcome["actual"]["delivered"], 0)
            for key in SIDES:
                self.assertEqual(outcome[key]["delivered"], 1)
                self.assertEqual(outcome[key]["other_goal"], 1)
                self.assertIsNone(outcome[key]["writer_matches"])

    def test_same_automatic_edit_can_create_a_paired_loss_without_breaking_a_success(self):
        def row(arm, writer, before, after):
            return dict(panel=1, width=2, target=3, incumbent=1, arm=arm, slot=arm,
                        writer_goal=writer, actual=before, east=after, west=0 if arm == "off" else before)
        # Only off rebuilds I. It can switch to a delivery while stale keeps W.
        cases = [row("off", None, 1, 3), row("stale", 0, 0, 0), row("current", 3, 3, 3)]
        counts = contrast(cases)
        self.assertEqual(counts["actual"]["correct_to_writer"], 0)
        self.assertEqual(counts["east"]["correct_to_writer"], 1)
        self.assertEqual(counts["actual"]["stale_match"], counts["east"]["stale_match"])
        for changed in (cases[:-1], cases + cases[:1], [dict(cases[0], writer_goal=3), *cases[1:]]):
            with self.assertRaises(ValueError):
                contrast(changed)

    def test_distance_without_a_workflow(self):
        for i in range(4):
            cmds = [" ".join(("materialize", *PAIRS[i])), "publish"]
            outputs = [PAIRS.index(tuple(rewrite(cmds, i, k)[0].split()[1:])) for k in SIDES]
            for w in range(4):
                self.assertEqual(outputs.count(w), int((i ^ w).bit_count() == 1))
