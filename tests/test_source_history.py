"""Use the sealed v12 public projection to check history-conditioned counts."""
from copy import deepcopy
from pathlib import Path
import unittest

from rigidity_benchmark.runner import load
from rigidity_benchmark.source_history import analyze, classify


class HistoryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = Path(__file__).resolve().parents[1]/"research/benchmark-results/release-v12-mirror"
        cls.bank = load(source/"result.json")

    def test_ownership_and_success(self):
        bank = classify(self.bank)
        self.assertEqual(len(bank), 16)
        self.assertEqual(sum(h["both_orders"] for h in bank.values()), 4)
        tampered = deepcopy(self.bank)
        tampered["histories"][0]["old_tasks"][0]["exact"] = False
        with self.assertRaises(ValueError):
            classify(tampered)

    def test_no_synthetic_cases_without_support(self):
        s = analyze(self.bank, [])
        for cells in s["matched"].values():
            for group in cells.values():
                self.assertEqual(group["note"]["states"], 0)
                self.assertEqual(group["trace"]["blocks"], 0)
