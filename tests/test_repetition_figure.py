"""Plotting cannot change the matched denominator or convert absent levels to zero."""
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.cross_analysis import write_csv
from rigidity_benchmark.repetition_analysis import SEQUENCES, primary
from rigidity_benchmark.repetition_design import MENUS, STUDY, WORLDS, assignments
from rigidity_benchmark.repetition_figure import METRICS, checked_data, points
from rigidity_benchmark.runner import save


class FigureSourceTests(unittest.TestCase):
    def setUp(self):
        self.storage = TemporaryDirectory()
        self.addCleanup(self.storage.cleanup)
        self.folder = Path(self.storage.name)
        self.pairs = []
        for a, w, (p, n) in product(assignments(), WORLDS, MENUS):
            self.pairs.append(a | {"world": w, "panel": p, "level": n, "both_informed": True}
                              | dict.fromkeys(METRICS, 0))
        cells = {f"{s}/{w}/{p}/{n}": {"delta_sums": dict.fromkeys(METRICS, 0)}
                 for s, w, (p, n) in product(SEQUENCES, WORLDS, MENUS)}
        save(self.folder / "summary.json", {"study": STUDY, "mode": "scripted",
                                            "primary": primary(self.pairs), "cells": cells})

    def test_missing_swap_is_not_an_observed_zero(self):
        write_csv(self.folder / "pairs.csv", self.pairs)
        data, _ = checked_data(self.folder)
        self.assertEqual(points(data, "repeat", "stable", "fixed", 4, "exact"), [0]*8)
        with self.assertRaises(ValueError):
            points(data, "repeat", "stable", "swap", 4, "exact")

    def test_changed_plot_total_fails(self):
        self.pairs[0]["exact"] = -1
        write_csv(self.folder / "pairs.csv", self.pairs)
        with self.assertRaisesRegex(ValueError, "Panel totals"):
            checked_data(self.folder)

    def test_duplicate_block_fails(self):
        write_csv(self.folder / "pairs.csv", self.pairs[:-1]+[self.pairs[0]])
        with self.assertRaisesRegex(ValueError, "Duplicate pairing"):
            checked_data(self.folder)
