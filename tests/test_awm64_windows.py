"""Synthetic panels only. No API or network access."""

from unittest import TestCase

from rigidity_benchmark.awm64_design import ARMS
from rigidity_benchmark.awm64_interrupted import schedule
from rigidity_benchmark.awm64_windows import support
from tests.test_awm64_periods import artificial


class WindowTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups, _, cls.rows = artificial("b")
        cls.positions = {(g["owner"], x["width"], x["changed"], x["arm"]): i
                         for i, (g, x) in enumerate(schedule(cls.groups))}
        cls.writer = cls.groups[0]["owner"]

    def panel(self, losses, stop=None):
        windows = []
        start = 0
        for i in sorted(losses):
            windows.append((self.rows[start:i], self.rows[i]["slot"]))
            start = i + 1
        if start < len(self.rows[:stop]):
            windows.append((self.rows[start:stop], None))
        unopened = [] if stop is None else [r["slot"] for r in self.rows[stop:]]
        return support(self.groups, windows, unopened)

    def test_unknown_fact_blocks_three_methods_but_only_one_quartet_each(self):
        a = self.positions[self.writer, 8, True, "facts"]
        b = self.positions[self.writer, 8, False, "procedure"]
        result = self.panel([a, b])
        for method in result["methods"].values():
            for unit in method.values():
                self.assertEqual((unit["ceiling"], unit["observed"]), (95, 95))
                self.assertEqual(sum(unit["within_period"].values()) + unit["cross_period"], 95)

    def test_stable_fact_and_different_changed_memory(self):
        a = self.positions[self.writer, 2, False, "facts"]
        b = self.positions[self.writer, 8, True, "procedure"]
        result = self.panel([a, b], max(a, b) + 1)
        for key, method in result["methods"].items():
            limit = 95 if key == "procedure" else 96
            self.assertEqual(method["changed"]["ceiling"], limit)
            self.assertEqual(method["stable_and_changed"]["ceiling"], limit - 1)
            self.assertLess(method["changed"]["observed"], limit)
        self.assertEqual(result["bounds"]["unknown"], 2)
        self.assertGreater(result["bounds"]["unopened"], 0)

    def test_two_remaining_arms_can_match_across_a_gap(self):
        block = sorted((self.positions[self.writer, 16, True, a], a) for a in ARMS)
        facts = next(i for i, a in block if a == "facts")
        far, arm = max(block, key=lambda v: abs(v[0] - facts))
        result = self.panel([min(far, facts) + 1])
        self.assertEqual(result["methods"][arm]["changed"]["cross_period"], 1)
        self.assertEqual(result["bounds"]["versus_facts"][arm]["registered_net"], 96)

    def test_no_breaks_or_only_consecutive_gaps(self):
        self.assertEqual(self.panel([])["methods"]["procedure"]["changed"]["within_period"], {1: 96})
        result = self.panel([0, 1], 2)
        self.assertEqual(result["period_counts"], [0, 0])
        self.assertEqual(result["bounds"]["observed"], 0)

    def test_unsupported_periods(self):
        tail = [r["slot"] for r in self.rows[2:]]
        with self.assertRaises(ValueError):
            support(self.groups, [(self.rows[:2][::-1], None)], tail)
        with self.assertRaises(ValueError):
            support(self.groups, [(self.rows[:1], None), (self.rows[1:2], None)], tail)
        with self.assertRaises(ValueError):
            support(self.groups, [(self.rows[:1], self.rows[0]["slot"])], tail)
