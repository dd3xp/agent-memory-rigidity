"""Counterexamples to interpreting the score of a fixed command list as adaptation."""
from unittest import TestCase

from research.availability_control import first_commands, run, verify_first_step
from rigidity_benchmark.selective_graph import EMPTY, STAGED, Graph, ORDER


class AccessInvariant(TestCase):
    def graph(self, goal):
        return Graph({"w0": ("materialize", 5888, "old")}, ORDER, goal)

    def test_first_step_partition(self):
        self.assertEqual(len(set(first_commands())), 35)
        self.assertEqual(verify_first_step(self.graph("east")),
                         {"terminal_rejection": 31, "merged": 3, "direct_change": 1})

    def test_immediate_publication(self):
        for goal in ("neither", "east", "west"):
            graph = self.graph(goal)
            existing = run(graph, STAGED, ["publish"])
            expired = run(graph, EMPTY, ["publish"])
            self.assertEqual(existing == expired, goal != "neither")
            self.assertEqual(expired, [("rejected", 0)])

    def test_an_extra_read_clears_the_checked_product(self):
        graph = self.graph("neither")
        for commands in (["reset", "publish"], ["read w0/1", "publish"], ["read unavailable", "publish"]):
            self.assertEqual(run(graph, STAGED, commands), run(graph, EMPTY, commands))
            self.assertEqual(run(graph, STAGED, commands)[-1][0], "rejected")

    def test_a_successful_revision_does_not_need_the_original_product(self):
        graph = self.graph("west")
        commands = ["read w0/1", "read w0/0", "materialize "+" ".join([ORDER[0], ORDER[0]]), "publish"]
        result = run(graph, EMPTY, commands)
        self.assertEqual(result, run(graph, STAGED, commands))
        self.assertEqual(result[-1][0], "published")
        self.assertEqual(sum(charge for _, charge in result), 12288)
