"""Synthetic cold evidence for the two-gap comparison. No model access."""

from copy import deepcopy
from unittest import TestCase

from rigidity_benchmark.awm64_interrupted import schedule
from rigidity_benchmark.awm64_window_effects import window_effects
from tests.test_awm64_periods import artificial


class MissingCostTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups, cls.history, cls.rows = artificial("b")
        cls.slots = [item for _, item in schedule(cls.groups)]
        rows = cls.rows
        cls.windows = [(rows[:7], rows[7]["slot"]), (rows[8:10], rows[10]["slot"]), (rows[11:], None)]

    def test_cost_is_matched_and_only_complete_contrasts_are_registered(self):
        data = window_effects(self.groups, self.history, self.windows)
        self.assertFalse(data["complete_panel"])
        for arm, pull in data["scopes"]["assigned"].items():
            gaps = sum(self.slots[i]["width"] > 1 and self.slots[i]["changed"] and
                       self.slots[i]["arm"] in ("facts", arm) for i in (7, 10))
            self.assertEqual(pull["pairs"], 96-gaps)
            self.assertEqual(pull["contrast"]["excess"], 12*(96-gaps))
            self.assertEqual(pull["complete_primary"], not gaps)
            self.assertEqual(pull["transitions"]["harm"], pull["transitions"]["total"])
            self.assertEqual(sum((x["contrast"] or {}).get("excess", 0) for x in pull["by_period"].values()),
                             pull["contrast"]["excess"])

    def test_history_subset_never_changes_main_denominator(self):
        history = deepcopy(self.history)
        for record in history:
            record["notes"]["procedure"] = None
        data = window_effects(self.groups, history, self.windows)
        for arm in data["scopes"]["assigned"]:
            self.assertEqual(data["scopes"]["assigned"][arm]["assigned"], 96)
            self.assertIsNone(data["scopes"]["joint_memory"][arm]["contrast"])
            self.assertEqual(data["scopes"]["v47_eligible"][arm]["writers"], 0)

    def test_invalid_order_or_changed_charge_is_rejected(self):
        for kind in ("order", "charge"):
            windows = deepcopy(self.windows)
            if kind == "charge":
                windows[0][0][0]["result"]["cost"] += 1
            else:
                windows[1][0].reverse()
            with self.assertRaises(ValueError):
                window_effects(self.groups, self.history, windows)
