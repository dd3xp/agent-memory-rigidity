"""Insertion sensitivity stays distinct from observed products and from note identity."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark.common34_design import plan
from rigidity_benchmark.common34_gates import E, F, M, W, simulate_prefix, tally
from rigidity_benchmark.diversity_state import environment, sites
from rigidity_benchmark.rebuild_state import EmptyGraph, LEFT, products
from rigidity_benchmark.split_release import PAIRS, build


class PrefixTests(TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        panel = plan()["schedule"][0]
        cls.r = next(r for r in panel["sequence"] if r["width"] == 1 and r["arm"] == W)
        cls.old, cls.target = PAIRS[cls.r["reference"]], PAIRS[cls.r["target"]]
        seed = panel["menu_seed"]
        setup = seed, 1, cls.r["rotation"]
        ref = build(folder/"ref", panel["heldout"], seed, "distinct", 4, cls.target)
        cls.task = environment(folder/"real", ref, cls.target, *setup)
        cls.graph = EmptyGraph(sites(*setup), cls.old, cls.r["goal"])
        cls.hashes = products(cls.task, cls.old)
        cls.addClassCleanup(cls.graph.distance.cache_clear)

    def apply(self, pair, suffix=("publish",), tool="materialize"):
        batch = [" ".join((tool, *pair)), *suffix]
        record = dict(self.r, commands=batch, outcome=self.graph.evaluate("execute", batch))
        observed = record["outcome"]
        result = simulate_prefix(self.task, self.graph, self.old, self.hashes, record)
        self.assertFalse(observed["delivered"])
        self.assertIsNone(observed["submitted"])
        self.assertEqual(observed["work"], 0)
        return result

    def test_all_sites_both_orders_can_restore_delivery(self):
        result = self.apply(self.target)
        self.assertEqual(len(result["variants"]), 8)
        self.assertEqual((result["product"], result["work"]), ("accepted", 12288))

    def test_old_order_can_still_fail(self):
        self.assertEqual(self.apply(PAIRS[self.r["source_order"]])["product"], W)
        self.assertEqual(self.apply(self.old)["product"], E)

    def test_do_not_add_a_missing_publication(self):
        self.assertEqual(self.apply(self.target, ())["product"], "no_product")

    def test_no_unscheduled_tool_or_extra_budget(self):
        self.assertEqual(self.apply(self.target, tool="lookup")["state"], "no_site")
        self.assertEqual(self.apply(self.target, ["reset"]*(LEFT-2))["state"], "budget")

    def test_gate_interaction_is_not_additive(self):
        cells = {10: {F: ("no_product", "accepted"), M: ("accepted", "accepted"),
                      E: ("no_product", E), W: ("no_product", W)}}
        self.assertEqual([tally(cells, x)["net"] for x in ((), (F,), (E, W), (F, E, W))], [0, 0, 0, 2])
        with self.assertRaises(ValueError):
            tally({0: {}}, ())
