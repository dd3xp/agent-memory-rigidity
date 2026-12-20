"""Negative controls for the fixed-workspace generator, using local files only."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.fixed_menu_control import (
    label_balance, layouts, masked_request, panel, verify_routes,
)
from rigidity_benchmark.rebuild_state import products
from rigidity_benchmark.selective_graph import METHODS
from rigidity_benchmark.split_prices import inspect
from rigidity_benchmark.split_release import PAIRS, build
from rigidity_benchmark.split_tools import menu
from rigidity_benchmark.selective_control import target_for


class FixedMenus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        root = Path(cls.temp.name)
        cls.old = PAIRS[0]
        target = target_for(cls.old, "east")
        cls.ref = build(root/"ref", 12831, 7321, "distinct", 4, target)
        cls.tasks, cls.rows = {}, []
        for width, rotation, names in layouts():
            task = inspect(panel(root/f"{width}-{rotation}", cls.ref, names), target)
            cls.tasks[width, rotation] = task
            digest, n = masked_request(task)
            cls.rows.append(dict(methods=width, rotation=rotation, labels=names,
                                 masked=digest, wire_bytes=n))

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_only_method_names_vary(self):
        self.assertGreater(label_balance(self.rows), 0)
        self.assertEqual(len({r["masked"] for r in self.rows}), 1)
        for (width, _), t in self.tasks.items():
            self.assertEqual(len(t.families), 4)
            self.assertEqual(len({x["kind"] for x in menu(t)}), width)
            self.assertEqual(sum(x["kind"] == "materialize" for x in menu(t)), 4 if width == 1 else 1)
            self.assertEqual(t.families[t.case["anchor"]], self.ref.families[self.ref.case["anchor"]])

    def test_duplicate_and_distinct_same_success_routes(self):
        counts = []
        for w in range(1, 5):
            task = self.tasks[w, 0]
            counts.append(verify_routes(task, self.old, "east", products(task, self.old)))
        self.assertTrue(all(v == counts[0] for v in counts))
        self.assertEqual(counts[0]["correct"], 8)

    def test_reject_unbalanced_panels(self):
        for key, value in (("masked", "other"), ("labels", (METHODS[0],)*4), ("wire_bytes", 0)):
            rows = deepcopy(self.rows)
            rows[-1][key] = value
            with self.assertRaises(ValueError):
                label_balance(rows)
        with self.assertRaises(ValueError):
            label_balance(self.rows[1:])

    def test_reject_false_anchor(self):
        with self.assertRaises(ValueError):
            panel(Path(self.temp.name)/"wrong", self.ref, tuple(reversed(METHODS)))
