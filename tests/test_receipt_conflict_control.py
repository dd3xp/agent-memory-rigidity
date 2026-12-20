"""Offline controls for competing sources behind a rejected product."""
import unittest
from math import comb
from collections import Counter
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from rigidity_benchmark.diversity_syntax import order_request
from rigidity_benchmark.receipt_conflict_control import (
    ARMS, OUTCOMES, Scene, certify, classify, contrast, files, mask, products,
    receipt_contrast, scenes, staged,
)
from rigidity_benchmark.selective_graph import Graph, sign_distribution
from rigidity_benchmark.selective_reuse_control import observation
from rigidity_benchmark.split_control import edit_mask
from rigidity_benchmark.split_release import PAIRS


class ReceiptConflictTest(unittest.TestCase):
    def test_sources_cross_both_targets_and_receipts(self):
        seen = Counter()
        for s in scenes():
            self.assertEqual(set(s.origins), {s.target ^ 1, s.target ^ 2})
            a, b = s.origins
            self.assertIsNone(s.writer(a, "off"))
            self.assertNotEqual(s.writer(a, "aligned"), s.writer(a, "contrary"))
            self.assertEqual(s.writer(a, "aligned"), s.writer(b, "contrary"))
            self.assertEqual(s.writer(b, "aligned"), s.writer(a, "contrary"))
            for i, arm in product(s.origins, ARMS[1:]):
                writer = s.writer(i, arm)
                side = s.target ^ s.origins[writer % 2]
                seen[writer, side, arm, s.width] += 1
        expected = product(range(8), (1, 2), ARMS[1:], range(1, 5))
        self.assertEqual(seen, Counter(expected))
        with self.assertRaises(ValueError):
            Scene(0, 0, 2)

    def test_same_error_shift_can_hide_different_delivery_losses(self):
        swap = contrast("repeat", "repeat", "opposite")
        loss = contrast("target", "target", "opposite")
        self.assertEqual((swap["opposite_shift"], loss["opposite_shift"]), (1, 1))
        self.assertEqual((swap["lost_vs_off"], loss["lost_vs_off"]), (0, 1))
        self.assertEqual((swap["error_swap"], loss["error_swap"]), (1, 0))
        for off, a, b in product(OUTCOMES, repeat=3):
            d = contrast(off, a, b)
            self.assertEqual(d["opposite_shift"], -contrast(off, b, a)["opposite_shift"])
            self.assertEqual(d["gained_vs_aligned"] - d["lost_vs_aligned"],
                             int(b == "target") - int(a == "target"))
        with self.assertRaises(ValueError):
            contrast("pending", "target", "target")

    def test_no_note_receipt_control_cancels_a_fixed_error(self):
        self.assertEqual(receipt_contrast("repeat", "opposite")["matching_minus_other"], 0)
        self.assertEqual(receipt_contrast("opposite", "repeat")["matching_minus_other"], 0)
        self.assertEqual(receipt_contrast("direct", "repeat")["matching_minus_other"], 2)
        self.assertEqual(receipt_contrast("absent", "target")["matching_minus_other"], 0)
        with self.assertRaises(ValueError):
            receipt_contrast("target", "pending")

    def test_swap_thresholds_include_ties_in_denominator(self):
        for m, minimum in [(5, None), (6, 6), (8, 8), (12, 10), (16, 13), (32, 23), (64, 41)]:
            passing = []
            for wins in range(m//2, m+1):
                tally = sign_distribution(wins, m-wins, 64)
                tail = sum(comb(m, k) for k in range(m+1) if abs(2*k-m) >= abs(2*wins-m))
                self.assertEqual(tally["ties"], 64-m)
                self.assertEqual(tally["two_sided_p"], tail/2**m)
                if wins >= m-wins and tail*20 <= 2**m:
                    passing.append(wins)
            self.assertEqual(min(passing, default=None), minimum)

    def test_independent_wire_and_action_boundaries(self):
        s = Scene(1, 0, 4)
        with TemporaryDirectory() as d:
            base, expected = files(Path(d), s, 30051703, 30051803)
            labels = products(base, s.target)
            wires = set()
            for incumbent in s.origins:
                task = staged(base, s, incumbent)
                req = order_request("fixture", observation(task, "fixture", [], "fixture").content)
                wires.add(mask(req, incumbent, "fixture")[2])
                with self.assertRaises(ValueError):
                    mask(req, incumbent, None)
                with self.assertRaises(ValueError):
                    mask(req, incumbent ^ 3, "fixture")
                req.content["historical_facts"].append({"fixture": True})
                with self.assertRaises(ValueError):
                    mask(req, incumbent, "fixture")
                orders = PAIRS[incumbent]
                graph = Graph(expected, orders, edit_mask(orders, PAIRS[s.target]))
                for status in ("invalid", "refusal", "output_limit"):
                    self.assertEqual(classify(graph.evaluate(status, None), incumbent, s.target), "absent")
                report = certify(task, graph, labels, incumbent, s.target)
                self.assertEqual((report["opposite"], report["probes"]), (8, 7))
                with self.assertRaises(ValueError):
                    staged(base, s, s.target)
            self.assertEqual(len(wires), 1)


if __name__ == "__main__":
    unittest.main()
