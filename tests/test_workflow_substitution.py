"""Reconcile repriced substitutions with the published price screens and costs."""

import json
import unittest
from pathlib import Path

from research.paper import workflow_substitution as ws


class WorkflowSubstitution(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        payload = json.loads((ws.SOURCE / "main-aggregates.json").read_bytes())
        cls.branch = payload["models"]["gemini-3.5-flash-lite"]
        cls.result = ws.build()

    def test_snapshot_and_guide(self):
        here = Path(ws.__file__).parent
        expected = json.dumps(self.result, sort_keys=True, indent=2) + "\n"
        self.assertEqual((here / "workflow-substitution.json").read_text("utf8"), expected)
        guide = (here / "WORKFLOW-EVIDENCE.zh-CN.md").read_text("utf8")
        self.assertIn("workflow-substitution.json", guide)
        self.assertIn("workflow_substitution.py", guide)

    def test_price_screens_are_nested_but_miss_precedes_pattern(self):
        rows = [self.result["widths"][w] for w in ws.WIDTHS]
        for key, counts in (("harm", [5, 6, 6]), ("pair_screen_harm", [5, 5, 6]),
                            ("screen", [29, 25, 30]), ("isolated", [5, 5, 5])):
            self.assertEqual([row["counts"][key] for row in rows], counts)
        for key, bounds in (("harm_in_screen", [[5, 5], [5, 5], [5, 6]]),
                            ("harm_missing_in_screen", [[0, 0], [0, 0], [0, 1]]),
                            ("harm_outside_screen", [[0, 0], [1, 1], [0, 1]])):
            self.assertEqual([row["bounds"][key] for row in rows], bounds)
        self.assertEqual(self.result["bounds"]["harm_in_screen"], [15, 16])

    def test_facts_and_self_cover_all_orders(self):
        a = self.result["counts"]
        self.assertEqual([a[k] for k in ("harm", "joint_low", "joint_old", "facts_other",
                                         "facts_rejected")], [17, 75, 1, 1, 2])
        self.assertEqual(a["harm"] + a["joint_low"], 92)
        self.assertEqual(a["joint_low"] + a["facts_other"] + a["facts_rejected"], 78)
        self.assertEqual(a["harm"] + a["joint_old"] + 78, a["orders"])
        self.assertEqual((a["joint_old_low_lm"], a["joint_old_low_rule"]), (0, 1))

    def test_losses_and_gains_move_together(self):
        b = self.result["bounds"]
        cells = self.branch["scientific"]["assigned"]["cells"]
        for label, arm, gain, lost, missed in [
            ("lm", ws.LM, [16, 17], [1, 2], 3), ("rule", ws.RULE, [17, 18], [3, 4], 4)
        ]:
            raw = [cells[w + "-changed"]["totals"][arm] for w in ws.WIDTHS]
            self.assertEqual(b["old_low_" + label], gain)
            self.assertEqual(b["joint_low_lost_" + label], lost)
            self.assertEqual(b["harm_low_" + label], [16, 17])
            for recovered, cost in zip(gain, lost):
                self.assertEqual(78 + recovered - cost, sum(row["optimal"] for row in raw))
                self.assertEqual(18 - recovered + cost, missed)
            self.assertEqual(96 - sum(row["delivered"] for row in raw), missed)

    def test_subset_matters_for_joint_misses_only_in_eight(self):
        loose = ws.describe(self.branch, use_practice_counts=False)
        self.assertEqual(loose["bounds"]["double_rejection"], [0, 1])
        self.assertEqual(loose["bounds"]["harm_low_rule"], [15, 17])
        self.assertEqual(loose["bounds"]["harm_low_either"], [17, 17])
        self.assertEqual(self.result["bounds"]["double_rejection"], [0, 0])
        self.assertEqual(self.result["bounds"]["harm_low_both"], [15, 17])
        self.assertEqual(self.result["bounds"]["harm_low_either"], [17, 17])
        for w in ("2", "16"):
            self.assertEqual(self.result["widths"][w], loose["widths"][w])
        self.assertEqual(self.result["widths"]["8"]["bounds"]["harm_low_rule"], [6, 6])
        self.assertEqual(self.result["widths"]["16"]["bounds"]["harm_low_lm"], [6, 6])

    def test_anonymous_frequencies_allow_shared_rejections(self):
        self.assertEqual(set(ws.miss_groups(3, 2, 2)), {(0, 1, 1, 1), (1, 0, 0, 2)})
        self.assertEqual(list(ws.miss_groups(2, 3, 1)), [])
        self.assertEqual(list(ws.allocate((1, 3, 0, 0), 2, both_low=1)), [(1, 1, 0, 0)])

    def test_reject_unknown_or_contradictory_counts(self):
        with self.assertRaises(ValueError):
            ws.describe(dict(self.branch, complete=False))
        full = self.branch["price_response"]["assigned"]["8"]
        cell = self.branch["scientific"]["assigned"]["cells"]["8-changed"]
        with self.assertRaises(ValueError):
            ws.analyze_width(cell, dict(full, pattern_order=[ws.RULE, ws.LM, ws.P]), None)
        with self.assertRaises(ValueError):
            ws.analyze_width(cell, dict(full, patterns={"100": 7, "000": 18}), None)
        with self.assertRaises(ValueError):
            ws.analyze_width(cell, dict(full, patterns={"100": 5, "000": 16, "miss": 4}), None)


if __name__ == "__main__":
    unittest.main()
