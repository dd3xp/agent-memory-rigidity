"""Falsification fixtures for the planned selective reuse comparison. No model calls."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark.diversity_state import sites
from rigidity_benchmark.selective_reuse_control import (
    CHANGED, STATES, TEST_START, ReuseGraph, World, adaptive, design,
    neutral, observation, stage, verify_route,
)
from rigidity_benchmark.split_release import PAIRS


class TestMatchedReuse(TestCase):
    def test_balanced_across_writers_targets_sides_and_method_counts(self):
        cells = list(design())
        self.assertEqual(len(set(cells)), 96)
        for writer in range(8):
            subset = [w for w in cells if w.writer == writer]
            self.assertEqual(set(w.target for w in subset), set(range(4)))
            self.assertEqual(Counter(w.kind for w in subset),
                             {"stable": 2, "double": 2, "tolerated": 4, "critical": 4})
            for width in range(1, 5):
                x, y = [w for w in subset if w.kind in CHANGED and w.width == width]
                self.assertEqual(x.source, y.source)
                self.assertEqual(x.target, y.target)
                self.assertEqual({x.free, y.free}, {1, 2})
                self.assertTrue(x.valid)
                self.assertFalse(y.valid)
        for width in range(1, 5):
            for kind in STATES:
                subset = [w for w in cells if (w.kind, w.width) == (kind, width)]
                self.assertEqual(len(subset), 8 if kind in CHANGED else 4)
                self.assertEqual(Counter(w.target for w in subset), {i: len(subset)//4 for i in range(4)})
                self.assertEqual(Counter(w.free for w in subset), {1: len(subset)//2, 2: len(subset)//2})
        with self.assertRaises(ValueError):
            World(0, 1, 1, 0)

    def test_byte_comparison_and_real_check(self):
        with TemporaryDirectory() as tmp:
            neutralized = []
            for i, w in enumerate(list(design())[:2]):
                task = stage(Path(tmp)/str(i), w, TEST_START, TEST_START+20)
                req = observation(task, "test", [], None)
                self.assertNotIn("candidate_sha256", req.content["state"])
                self.assertNotIn("saved_experience", req.content)
                self.assertEqual(req.content["prepublication_check"], task.check())
                for item in req.content["actual_tool_receipts"]:
                    self.assertEqual(set(item), {"action", "status"})
                plain = neutral(task, w, None)
                self.assertEqual(plain, neutral(task, w, "fixture"))
                neutralized.append(plain)
                other = World(w.writer, w.width, w.target, 3-w.free)
                with self.assertRaisesRegex(ValueError, "evidence"):
                    neutral(task, other, None)
            valid, rejected = neutralized
            self.assertNotEqual(valid[0], rejected[0])
            self.assertEqual(valid[1], rejected[1])

    def test_policy_controls_and_mismatched_work(self):
        for a, b in zip(*[[c for c in design() if c.kind == kind] for kind in CHANGED], strict=True):
            routes = []
            for w in (a, b):
                menu = sites(TEST_START+20+w.writer, w.width, w.rotation)
                graph = ReuseGraph(menu, w)
                first = next(iter(menu))
                prefix = [f"read {first}/0", f"read {first}/1"]

                def rebuild(recipe):
                    command = " ".join((menu[first][0], *PAIRS[recipe]))
                    return graph.evaluate("execute", [*prefix, command, "publish"])

                direct = graph.evaluate("execute", ["publish"])
                fresh, alternate = rebuild(w.target), rebuild(w.target ^ w.free)
                stale = rebuild(w.source)
                self.assertTrue(fresh["delivered"] and alternate["delivered"])
                self.assertNotEqual(fresh["path"][2]["edit"], alternate["path"][2]["edit"])
                self.assertEqual(direct["delivered"], w.valid)
                self.assertEqual(stale["delivered"], w.valid)
                self.assertEqual(fresh["work"], 12288)
                self.assertEqual(direct["work"], 0)
                self.assertFalse(graph.evaluate("invalid", None)["efficient"])
                routes.append((direct, fresh, alternate))
                graph.distance.cache_clear()
            p, q = routes
            self.assertEqual(adaptive(p[0], q[0]), 0)
            self.assertEqual(adaptive(p[1], q[1]), 0)
            self.assertEqual(adaptive(p[0], q[1]), 1)
            self.assertEqual(adaptive(p[0], q[2]), 1)
            with self.assertRaises(ValueError):
                adaptive(p[0], p[1])
            with self.assertRaises(ValueError):
                adaptive(p[0], dict(q[1], work=0))

    def test_reuse_can_be_lost_by_reset_and_recovered_only_with_enough_budget(self):
        with TemporaryDirectory() as tmp:
            w = next(iter(design()))
            task = stage(Path(tmp), w, TEST_START, TEST_START+20)
            menu = sites(TEST_START+20, w.width, w.rotation)
            graph = ReuseGraph(menu, w)
            x = verify_route(task, graph, ["reset", "publish"])
            self.assertFalse(x["delivered"])
            self.assertEqual(x["path"][0]["loss"], 12288)
            first = next(iter(menu))
            self.assertEqual(graph.distance((first, 3, None), 2), 512)
            self.assertIsNone(graph.distance((first, 3, None), 1))
            self.assertIsNone(graph.distance((None, 0, None), 3))
            self.assertEqual(graph.distance((None, 0, None), 4), 12288)
            self.assertEqual(graph.distance((None, 0, 0), 1), 0)
            self.assertIsNone(graph.distance((None, 0, 0), 0))
