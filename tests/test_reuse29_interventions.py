"""Known success, prior-order mistakes, and missing actions in a fixed deployment."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark.diversity_state import sites
from rigidity_benchmark.reuse29_design import plan, world_of
from rigidity_benchmark.reuse29_interventions import evaluate
from rigidity_benchmark.selective_reuse_control import ReuseGraph, stage
from rigidity_benchmark.split_release import PAIRS


class Substitutions(TestCase):
    def example(self, kind, strategy):
        g = plan()["schedule"][0]
        item = next(x for x in g["sequence"] if x["kind"] == kind)
        w = world_of(g["owner"], item)
        menu = sites(g["menu_seed"], w.width, w.rotation)
        graph = ReuseGraph(menu, w)
        self.addCleanup(graph.distance.cache_clear)
        name = next(iter(menu))
        commands = ["read "+name+"/0", "read "+name+"/1",
                    " ".join([menu[name][0], *PAIRS[w.source]]), "publish"]
        variants = {"rebuild": commands, "incomplete": commands[:-1], "early": ["publish"],
                    "rejected": ["read unavailable", *commands], "invalid": None}
        cmd = variants[strategy]
        result = graph.evaluate("execute" if cmd else "invalid", cmd)
        with TemporaryDirectory() as root:
            task = stage(Path(root), w, g["heldout"], g["menu_seed"])
            return evaluate(task, graph, dict(commands=cmd, outcome=result))

    def test_different_interventions(self):
        x = self.example("critical", "rebuild")
        self.assertTrue(x["wrong_prior"])
        self.assertFalse(x["publish_verified"]["delivered"])
        self.assertTrue(x["catalog_order"]["efficient"])
        self.assertEqual(x["catalog_order"]["work"], x["observed"]["work"])
        y = self.example("tolerated", "rebuild")
        self.assertTrue(y["observed"]["delivered"])
        self.assertTrue(y["publish_verified"]["efficient"])
        self.assertFalse(y["catalog_order"]["efficient"])
        self.assertEqual(y["both"]["work"], 0)

    def test_preserve_failures(self):
        for strategy in ("early", "invalid", "incomplete", "rejected"):
            mark = self.example("critical", strategy)
            self.assertEqual(mark["both"], mark["observed"])
            self.assertFalse(mark["observed"]["delivered"])
        self.assertFalse(self.example("tolerated", "incomplete")["both"]["delivered"])
