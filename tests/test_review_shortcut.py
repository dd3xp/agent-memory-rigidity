import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from rigidity_benchmark.review_design import reconstruct
from rigidity_benchmark.review_shortcut import controls, suffix
from rigidity_benchmark.semantic_design import RECIPE


class ReviewShortcutTest(unittest.TestCase):
    def test_no_guess_on_missing_or_masked_verdict(self):
        for signal in ("withheld", None):
            with self.assertRaises(ValueError):
                suffix(next(iter(RECIPE.values())), signal)
        with self.assertRaises(ValueError):
            suffix("absent", "verified")

    def test_order_and_visible_verdict_suffice(self):
        for order in RECIPE.values():
            self.assertEqual(suffix(order, "verified"), [["publish"]])
            other, = set(RECIPE.values()) - {order}
            self.assertEqual(suffix(order, "mismatch"), [["materialize", other], ["publish"]])

    def test_real_boundaries_and_no_cross_arm_contamination(self):
        parent = Path(__file__).resolve().parents[1] / "research/benchmark-results/release-v17-withdrawal"
        with TemporaryDirectory() as tmp:
            sites = reconstruct(parent, Path(tmp) / "worlds")
            before = [task.graph_state() for task, _, _ in sites.values()]
            result = controls(sites)
            self.assertEqual(before, [task.graph_state() for task, _, _ in sites.values()])
        self.assertEqual(result["sites"], 111)
        self.assertLess(result["staged_only_ceiling"], 111)
        policies = result["policies"]
        for signal, n in (("verified", 56), ("mismatch", 55)):
            self.assertEqual(policies["verdict_only"][signal]["shortest"], n)
            self.assertEqual(policies["preserve"][signal]["delivered"], n if signal == "verified" else 0)
            self.assertEqual(policies["flip"][signal]["delivered"], n if signal == "mismatch" else 0)
        self.assertEqual(policies["verdict_only"]["mismatch"]["work"], 55 * 256)
