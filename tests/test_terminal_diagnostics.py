"""Regression tests on the released, redacted data. No gateway access."""
import unittest
from pathlib import Path

from rigidity_benchmark.runner import load
from rigidity_benchmark.terminal_diagnostics import diagnose


class TerminalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = Path(__file__).resolve().parents[1] / "research/benchmark-results/release-v6-native-order"
        cls.report = diagnose(cls.source)

    def test_all_failures_include_real_budget_and_separate_simulated_suffix(self):
        self.assertEqual(self.report, load(self.source / "analysis/terminal-states.json"))
        natural = load(self.source / "result.json")
        failures = {e["first_slot"]: e["result"] for e in natural["episodes"] if not e["result"]["exact"]}
        self.assertEqual(set(failures), {r["first_slot"] for r in self.report["terminal_paths"]})
        self.assertEqual(len(failures), self.report["oracle_feasible"])
        for row in self.report["terminal_paths"]:
            self.assertEqual(failures[row["first_slot"]]["charged_work"], row["actual_work"])
            suffix = row["oracle_suffix_with_one_extra_decision"]
            self.assertEqual(suffix["path"][-1], ["publish"])
            self.assertEqual(row["terminal_state"] == "correct", suffix["additional_work"] == 0)

    def test_selected_strata_sum_to_full_assigned_contrast(self):
        assigned = load(self.source / "analysis/summary.json")["groups"]["origin_changed"]["pairing"]["assigned"]
        for split in (("both_apply_order", "just_one_applies", "neither_applies"),
                      ("two_previous_successes", "fewer_than_two")):
            groups = [self.report["changed_author_pairs"][s] for s in split]
            self.assertEqual(sum(g["pairs"] for g in groups), assigned["pairs"])
            self.assertEqual(sum(g["wrong_delta_count"] for g in groups),
                             assigned["procedure_only"] - assigned["facts_only"])
