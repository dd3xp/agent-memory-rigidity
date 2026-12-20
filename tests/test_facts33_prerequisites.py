"""Synthetic cold-cache cases for the prerequisite diagnostic."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark.competing_visibility_control import CompetingWorld
from rigidity_benchmark.facts33_prerequisites import label, partition, probe
from rigidity_benchmark.receipt_conflict_control import files, products, staged
from rigidity_benchmark.selective_graph import Graph
from rigidity_benchmark.split_control import edit_mask
from rigidity_benchmark.split_release import PAIRS


class Readiness(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        scene = CompetingWorld(2, 1, 0)
        base, layout = files(Path(tmp.name), scene, 33189, 33009)
        self.target = scene.target
        self.inc = scene.origins[0]
        self.labels = products(base, self.target)
        self.task = staged(base, scene, self.inc)
        old = PAIRS[self.inc]
        self.graph = Graph(layout, old, edit_mask(old, PAIRS[self.target]))
        self.cmd = " ".join(("materialize", *PAIRS[self.target]))

    def check(self, commands):
        before = deepcopy(commands)
        result = probe(self.task, self.graph, self.labels, self.inc, self.target, commands)
        self.assertEqual(commands, before)
        self.assertEqual(self.task.actions_used, 4)
        return result

    def test_legal_slot_and_both_orderings(self):
        z = self.check([self.cmd, "publish"])
        self.assertEqual((z["state"], z["route"], z["work"]), ("fixed", "target", 12288))
        self.assertEqual(len({(r["workspace"], r["first_shard"]) for r in z["variants"]}), 8)

    def test_never_change_the_order(self):
        for index, role in ((self.inc ^ 3, "opposite"), (self.inc, "repeat"),
                            (self.target ^ 3, "both_wrong")):
            operation = " ".join(("materialize", *PAIRS[index]))
            result = self.check([operation, "publish"])
            self.assertEqual((result["first_order"], result["route"]), (index, role))

    def test_no_implicit_publish(self):
        self.assertEqual(self.check([self.cmd])["route"], "absent")
        self.assertEqual(self.check([self.cmd, "reset", "publish"])["route"], "absent")

    def test_no_trimming(self):
        batch = [self.cmd] + ["reset"]*13
        self.assertEqual(self.check(batch)["state"], "fixed")
        result = self.check(batch+["publish"])
        self.assertEqual(result["state"], "budget")
        self.assertNotIn("route", result)

    def test_no_method_substitution(self):
        result = self.check([self.cmd.replace("materialize", "lookup"), "publish"])
        self.assertEqual(result["state"], "no_site")
        with self.assertRaises(ValueError):
            self.check(["publish"])

    def test_order_and_site_ambiguity(self):
        name = next(iter(self.graph.menu))
        batch = [self.cmd, f"read {name}/0", self.cmd, "publish"]
        result = self.check(batch)
        self.assertEqual(result["state"], "ambiguous")
        self.assertEqual({r["route"] for r in result["variants"]}, {"absent", "target"})
        self.assertEqual(label(dict(observed="absent", probe=result)), "ambiguous")


class Pairs(TestCase):
    def test_hold_the_writer_and_world_fixed(self):
        a = dict(arm="stale", display="facts", scene=3, side=0, target=1, incumbent=3,
                 writer=5, observed="target")
        b = dict(a, display="plus", observed="absent",
                 probe=dict(first_order=1, state="fixed", route="target", work=12288, variants=[]))
        order = ("facts", "plus")
        check = partition([b, a], order)
        self.assertEqual(check["pairs"]["stale"]["loss_missing_input_then_target"], 1)
        self.assertEqual(check["pairs"]["stale"]["diagnostic_target_to_target"], 1)
        for rows in ([a], [a, a], [a, dict(b, writer=1)], [a, dict(b, target=0)]):
            with self.assertRaises(ValueError):
                partition(rows, order)
