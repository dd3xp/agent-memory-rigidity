from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from research.paper.fragment_routes import (
    DATA_SEED, MENU_SEED, before_publish, files, menu_only, paths, visible_inputs,
)
from rigidity_benchmark.diversity_state import environment, sites
from rigidity_benchmark.fixed_menu_control import layouts
from rigidity_benchmark.rebuild_state import EmptyGraph
from rigidity_benchmark.selective_graph import EDITS
from rigidity_benchmark.split_release import PAIRS, build


class RouteTests(unittest.TestCase):
    def test_equal_menus_and_opaque_targets(self):
        self.assertEqual(visible_inputs({i: b"fixed" for i in range(4)}), 400)

    def test_one_target_specific_bit_fails(self):
        with self.assertRaises(ValueError):
            visible_inputs({i: bytes([i % 2]) for i in range(4)})

    def test_catalog_does_not_export_secret_fields(self):
        data = {"artifacts": [], "bytes_per_artifact": 5888, "kind": "advance",
                "workspace": "w0", "operation_work": 512}
        task = SimpleNamespace(catalog={"verified_workspaces": [data]*4,
                                        "current_view_contract": "sensitive"})
        self.assertNotIn(b"sensitive", menu_only(task))
        data["hint"] = 1
        with self.assertRaises(ValueError):
            menu_only(task)

    def test_file_mutation_rejected(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            ref = build(root / "base", DATA_SEED, MENU_SEED, "distinct", 4, PAIRS[1])
            task = environment(root / "view", ref, PAIRS[1], MENU_SEED, 3, 0)
            self.assertEqual(len(files(task)), 8)
            group = next(iter(task.families.values()))
            f = task.root / next(iter(group.values()))["file"]["path"]
            data = f.read_bytes()
            f.write_bytes(bytes([data[0] ^ 1]) + data[1:])
            with self.assertRaises(ValueError):
                files(task)

    def test_all_state_prefixes_independent_of_target(self):
        for width, rotation, _ in layouts():
            menu = sites(MENU_SEED, width, rotation)
            self.assertEqual(len(menu), 4)
            self.assertEqual(len(list(paths(menu))), 32)
            self.assertEqual(len({m[0] for m in menu.values()}), width)
            base = None
            for goal in EDITS:
                graph = EmptyGraph(menu, PAIRS[1], goal)
                count, edges = before_publish(graph)
                self.assertEqual((count, len(edges)), (29, 725))
                if base is None:
                    base = edges
                self.assertEqual(base, edges)

    def test_deliberately_broken_feedback_detectable(self):
        class HintGraph(EmptyGraph):
            def step(self, state, command):
                status, cost, nxt = super().step(state, command)
                return status, cost + self.goal, nxt

        menu = sites(MENU_SEED, 2, 0)
        a, b = (HintGraph(menu, PAIRS[0], goal) for goal in EDITS[:2])
        self.assertNotEqual(before_publish(a), before_publish(b))
