"""Constructive non-identification and counterfactual route matching."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.build_reuse import digest
from rigidity_benchmark.route_identity import (
    POLICIES, counterfactual, layouts, price, verify,
)
from rigidity_benchmark.runner import load
from rigidity_benchmark.semantic_design import read_packet
from rigidity_benchmark.strategy_lab import build

ROOT = Path(__file__).resolve().parents[1] / "research/benchmark-results"


class RouteIdentityTests(unittest.TestCase):
    def test_every_frozen_menu_and_minimum_diagnostic_set(self):
        graph = ROOT / "release-v9-repetition/graphs.json"
        answer = verify(load(graph))
        self.assertEqual(load(ROOT / "identification-controls/route-identity.json"),
                         answer | {"graphs_sha256": digest(graph.read_bytes())})
        self.assertEqual(answer["original_menus"], 112)
        self.assertEqual(answer["executed_paths"], 5632)
        self.assertEqual(answer["model_requests"], 0)
        counts = answer["count_with_loss_by_policy"]
        self.assertEqual([counts["fixed/transposed"][k] for k in POLICIES], [0, 64, 0, 0])
        self.assertEqual([counts["same_method/original"][k] for k in POLICIES], [64, 64, 0, 0])
        self.assertEqual([counts["swap/original"][k] for k in POLICIES], [48, 48, 48, 0])
        for level in ("1", "2", "3"):
            cell = answer["loss_separation"][level]
            self.assertEqual(cell["minimum"], 3)
            self.assertIn(["fixed/transposed", "same_method/original", "swap/original"], cell["panels"])
        self.assertIsNone(answer["loss_separation"]["4"]["minimum"])

    def test_only_matching_shard_prices_and_two_rows_change(self):
        c = next(layouts())
        a, b = c["anchor"], c["other"]
        with TemporaryDirectory() as d:
            base = build(Path(d), c["records_seed"], c["world"], "fixed", 1, menu_seed=c["menu_seed"])
            original = {p: p.read_bytes() for p in base.root.rglob("*") if p.is_file()}
            moved = counterfactual(base, a, b, move=True, transpose=True)
            self.assertEqual(base.observation(), moved.observation())
            self.assertEqual(base.case["target_sha256"], moved.case["target_sha256"])
            for path, raw in original.items():
                self.assertEqual(path.read_bytes(), raw)
            base.apply([["inspect_catalog"]])
            moved.apply([["inspect_catalog"]])
            before = base.catalog["verified_workspaces"]
            after = moved.catalog["verified_workspaces"]
            self.assertEqual([price(e) for e in before], [price(e) for e in after])
            for x, y in zip(before, after, strict=True):
                name = x["workspace"]
                if name in (a, b):
                    self.assertEqual(y["workspace"], b if name == a else a)
                    self.assertEqual(x["kind"], y["kind"])
                else:
                    self.assertEqual(x, y)
                for shard, desc in base.families[name].items():
                    self.assertEqual(read_packet(base.root, desc["file"]),
                                     read_packet(moved.root, moved.families[name][shard]["file"]))
            different = next(e["workspace"] for e in before if e["kind"] != "materialize")
            with self.assertRaises(ValueError):
                counterfactual(base, a, different, move=True)
            with self.assertRaises(ValueError):
                counterfactual(base, b, b, transpose=True)
