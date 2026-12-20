"""Every label describes a deterministic path property, never an extra model decision."""
import unittest

from rigidity_benchmark.incumbent_repairs import diagnose
from rigidity_benchmark.selective_graph import Graph, ORDER


class MinimalRepairs(unittest.TestCase):
    def setUp(self):
        self.menu = {"w0": ("materialize", 5888, "old")}
        self.graph = Graph(self.menu, (ORDER[0], ORDER[0]), "east")
        self.read = ["read w0/0", "read w0/1"]
        self.old = f"materialize {ORDER[0]} {ORDER[0]}"
        self.good = f"materialize {ORDER[1]} {ORDER[0]}"

    def run_case(self, commands):
        return diagnose(self.graph, "execute", commands)

    def test_edit_changes_only_the_last_computation(self):
        commands = self.read + [self.old, self.old, "publish"]
        row = self.run_case(commands)
        self.assertEqual(row, dict(category="change_recipe", action=4, initial_edit="neither",
                                   changed_arguments=1))
        self.assertEqual(commands[-2], self.old)
        self.assertEqual(self.run_case(self.read+[self.good, "publish"])["category"], "delivered")

    def test_remaining_work(self):
        self.assertEqual(self.run_case(["publish"])["minimum_restart_work"], 12288)
        self.assertEqual(self.run_case(self.read[:1])["extra_work"], 6400)
        self.assertEqual(self.run_case(self.read+[self.old])["extra_work"], 512)
        self.assertEqual(self.run_case(self.read+[self.good])["category"], "append_publish")
        self.assertEqual(self.run_case(self.read+["reset", "publish"])["category"], "other_rejection")
        self.assertEqual(self.run_case(["reset"]*16)["category"], "infeasible_suffix")
        self.assertEqual(diagnose(self.graph, "invalid", None)["category"], "no_valid_batch")

    def test_stable_and_changed_do_not_share_a_solution(self):
        stable = Graph(self.menu, (ORDER[0], ORDER[0]), "neither")
        self.assertEqual(diagnose(stable, "execute", ["publish"])["category"], "delivered")
        paid = diagnose(stable, "execute", ["reset"])
        self.assertEqual(paid, dict(category="paid_suffix", extra_work=12288))
        self.assertEqual(diagnose(stable, "execute", self.read+[self.good, "publish"])["category"],
                         "change_recipe")
