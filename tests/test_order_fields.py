"""Check the paired design, graph counterexamples and frozen release endpoints."""
from fractions import Fraction
from itertools import product
from pathlib import Path
from unittest import TestCase

from rigidity_benchmark.order_fields import (
    CODES, combine, joint, possibilities, supported, swaps, synthesize, term,
)
from rigidity_benchmark.selective_graph import Graph
from rigidity_benchmark.split_release import PAIRS


class CodeTests(TestCase):
    def test_all_binary_partitions(self):
        codes = {k for k in CODES if len(k) == 4 and k.isdigit()}
        codes.update("".join("1" if x == "0" else "0" for x in k) for k in list(codes))
        self.assertEqual(codes, {"".join(x) for x in product("01", repeat=4)} - {"0000", "1111"})

    def test_exact_combination_with_holes(self):
        self.assertEqual(combine([{-1, 1}, {-1, 1}, {0}]), [-2, 0, 2])
        self.assertEqual(swaps([0, 0]), 1)
        self.assertEqual(swaps([2, -1, 0, 1]), Fraction(3, 4))
        self.assertEqual(swaps([1]*43), Fraction(1, 2**42))

    def test_split_must_contain_observed_order(self):
        with self.assertRaises(ValueError):
            supported(1, [2, 3], {1: 1}, "none")
        self.assertEqual(supported(None, [None], {2: 1}, "none"), {0})
        self.assertEqual(supported(2, [1, 2, 3], {2: 1}, "0010"), {1})
        self.assertEqual(supported(2, [1, 2, 3], {2: 1}, "0110"), {0, 1})

    def test_different_v32_contributions(self):
        vals = []
        for arm, visible in product(("off", "stale"), (True, False)):
            r = dict(arm=arm, visible=visible, width=1, scene=1, side=1, incumbent=1, target=0)
            vals.append(term(32, 1, r)[1][2])
        self.assertEqual(vals, [1, -1, -1, 1])

    def test_minimum_requires_both_worlds(self):
        hits = dict.fromkeys(product(("facts", "note"), ("tolerated", "critical")), False)
        hits["note", "critical"] = hits["facts", "tolerated"] = True
        self.assertEqual(joint(hits), 0)
        hits["note", "tolerated"] = True
        self.assertEqual(joint(hits), -1)


class TraceTests(TestCase):
    def setUp(self):
        self.g = Graph({"w0": ("materialize", 5888, "old")}, PAIRS[2], "east")

    def run_batch(self, cmds):
        d = dict(terminal="execute", commands=cmds)
        result = self.g.evaluate("execute", cmds)
        return possibilities(self.g, 0, d, result)

    def test_direct_submission_and_blocked_suffix(self):
        self.assertEqual(self.run_batch(["publish"]), (None, [None]))
        cmd = " ".join(("materialize", *PAIRS[2]))
        self.assertEqual(self.run_batch([cmd, "publish"]), (None, [None]))
        self.assertEqual(self.run_batch(["read w0/0", "read w0/1", cmd]), (None, [None]))

    def test_actual_rebuild_and_overwrite(self):
        def cmd(n):
            return " ".join(("materialize", *PAIRS[n]))

        prefix = ["read w0/0", "read w0/1", cmd(1)]
        for n in range(4):
            current = self.run_batch(prefix+[cmd(n), "publish"])
            self.assertEqual(current, (n, [1, 2, 3] if n else [0]))

    def test_modified_charge(self):
        d = dict(terminal="execute", commands=["publish"])
        result = self.g.evaluate("execute", d["commands"])
        result["work"] += 1
        with self.assertRaises(ValueError):
            possibilities(self.g, 0, d, result)


class ReleaseTests(TestCase):
    def test_reconstruction_from_released_inputs(self):
        root = Path(__file__).resolve().parents[1]/"research"/"benchmark-results"
        d = synthesize(root)
        studies = list(d["studies"].values())
        self.assertEqual(sum(s["decisions"] for s in studies), 1456)
        self.assertEqual(sum(s["final_rebuilds"] for s in studies), 1142)
        self.assertEqual([s["net"] for s in studies], [18, 43, 21, -3, 2, 15, 4, 2])
        self.assertEqual([s["denominator"] for s in studies], [96, 64, 64, 32, 48, 32, 32, 32])
        self.assertEqual([s["support"]["none"] for s in studies][-1], list(range(-4, 7)))
        for code in CODES:
            resolved = list(range(26, 34)) if code == "full" else [29]
            self.assertEqual(d["resolved"][code], resolved)
