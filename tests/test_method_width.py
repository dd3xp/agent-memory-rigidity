"""Negative controls for the difference between templates and workspace labels."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.method_width import check, diagnose, restrict
from rigidity_benchmark.source_design import cases
from rigidity_benchmark.strategy_lab import build


class WidthTests(unittest.TestCase):
    def test_executable_grid(self):
        result = diagnose()
        self.assertEqual(result["model_calls"], 0)
        self.assertEqual(result["evaluations"], 16*7)
        n = 16*(1+2*(2+3+4))
        self.assertEqual(result["counts"], {
            "candidates": n*16, "incompatible": n*12, "delivered": n*2, "repaired": n*2,
            "inaccessible_files": (16*7*8-n)*2,
        })
        self.assertEqual(len({r["target_sha256"] for r in result["cases"]}), 16)
        self.assertEqual(sum(len(r["methods"]) == 1 for r in result["cases"]), 16*4)

    def test_reopened_entry_is_not_a_closed_graph(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            case = next(c for c in cases() if c["level"] == 4)
            t = build(root/"pool", case["records_seed"], case["world"], "fixed", 4, menu_seed=case["menu_seed"])
            small = restrict(t, case, root/"small", 1, "distinct")
            small.case["active"].append(next(k for k in t.families if k not in small.families))
            with self.assertRaisesRegex(ValueError, "Unlisted"):
                check(small)
