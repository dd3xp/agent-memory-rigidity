"""Exercise the difference between a legal translation and a literal replay."""
from itertools import product
import unittest

from rigidity_benchmark.fixed_menu_paths import entries
from rigidity_benchmark.fixed_menu_placebo import placebo, remap
from rigidity_benchmark.rebuild_state import EmptyGraph
from rigidity_benchmark.selective_graph import METHODS
from rigidity_benchmark.split_release import PAIRS


class Placebo(unittest.TestCase):
    def test_first_failure_and_reset(self):
        graph = EmptyGraph(entries(METHODS), PAIRS[0], "neither")
        other = EmptyGraph(entries((METHODS[0],)*4), PAIRS[0], "neither")
        tail = [" ".join([METHODS[1], *PAIRS[0]]), "publish"]
        cmd = ["read w1/0", "read w1/1", "reset", "read w2/0", "read w2/1", *tail]
        mapped = remap(graph, other, cmd)
        self.assertEqual(mapped, cmd)
        self.assertFalse(other.evaluate("execute", mapped)["delivered"])
        cmd = ["read w1/0", "read w1/1", "read w2/0", *tail]
        self.assertEqual(remap(graph, other, cmd), cmd)
        self.assertIsNone(remap(graph, other, None))

    def test_change_in_both_directions_only_when_not_translating(self):
        graph = EmptyGraph(entries(METHODS), PAIRS[0], "neither")
        for i, j in product(range(4), range(4)):
            cmds = [f"read w{i}/0", f"read w{i}/1", " ".join([METHODS[j], *PAIRS[0]]), "publish"]
            out = graph.evaluate("execute", cmds)
            alt = placebo(graph, dict(goal="neither", commands=cmds, outcome=out), (METHODS[0],)*4)
            self.assertEqual(alt["mapped_delivered"], i == j)
            self.assertEqual(alt["literal_loss"], i == j and i != 0)
            self.assertEqual(alt["literal_gain"], i != 0 and j == 0)
            self.assertEqual(alt["mapped_work"], alt["actual_work"])
