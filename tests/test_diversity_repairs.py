from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.diversity_design import assignments, target_for
from rigidity_benchmark.diversity_repairs import alternatives
from rigidity_benchmark.diversity_state import environment, sites
from rigidity_benchmark.rebuild_state import EmptyGraph, products
from rigidity_benchmark.split_release import build


class RepairChecks(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        person = assignments()[0]
        self.old = person.lesson.orders
        target = target_for(self.old, "east")
        ref = build(Path(tmp.name)/"base", person.heldout, person.menu_seed, "distinct", 4, target)
        self.task = environment(Path(tmp.name)/"files", ref, target, person.menu_seed, 4, 1)
        kinds = sites(person.menu_seed, 4, 1)
        self.graph = EmptyGraph(kinds, self.old, "east")
        self.hashes = products(self.task, self.old)
        other = list(kinds)[1]
        self.start = ["read "+name for name in self.task.families[other]]
        self.method = kinds[other][0]

    def route(self, edit):
        return self.start+[" ".join((self.method, *target_for(self.old, edit))), "publish"]

    def replay(self, actions):
        return alternatives(self.task, self.graph, self.old, self.hashes,
                            actions, self.graph.evaluate("execute", actions))

    def test_specific_and_double_repair(self):
        for edit, change in [("neither", ["east"]), ("west", ["east", "west"]),
                             ("both", ["west"]), ("east", [])]:
            outcome = self.replay(self.route(edit))
            self.assertEqual(outcome["change"], change)
            self.assertEqual(outcome["work"], 12288)
            self.assertEqual(outcome["method"], self.method)

    def test_overwrite_and_reset_are_preserved(self):
        path = self.route("east")[:-1]+["reset"]+self.route("west")
        result = self.replay(path)
        self.assertEqual(result["work"], 24576)
        self.assertEqual(result["steps"], len(path))
        self.assertEqual(result["change"], ["east", "west"])

    def test_missing_or_modified_witness(self):
        self.assertIsNone(self.replay(self.route("east")[:-1]))
        actual = self.graph.evaluate("execute", self.route("west"))
        with self.assertRaises(ValueError):
            alternatives(self.task, self.graph, self.old, self.hashes, self.route("neither"), actual)
