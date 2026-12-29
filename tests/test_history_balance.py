"""Regression tests for paired history-level cost ranges on anonymous v64 tables."""
from collections import Counter
from copy import deepcopy
from fractions import Fraction
import json
from pathlib import Path
from unittest import TestCase

from research.paper import history_balance as study
from research.paper.bill_warning import LOW, MID


class HistoryBalance(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = json.loads((study.SOURCE / "main-aggregates.json").read_bytes())
        cls.tables, cls.delta = study.distributions(cls.raw)
        cls.result = study.describe(cls.tables, cls.delta)

    def test_released_snapshot(self):
        file = Path(study.__file__).with_name("history-balance.json")
        self.assertEqual(json.loads(file.read_bytes()), self.result)
        self.assertEqual(study.calculate(), self.result)

    def test_frequencies_conserve_jobs_and_charges(self):
        self.assertTrue(self.tables)
        for table in self.tables:
            self.assertTrue(all(n > 0 for n in table.values()))
            self.assertEqual(sum(table.values()), 32)
            self.assertEqual(sum(b.switches * n for b, n in table.items()), 17)
            self.assertEqual(sum(b.extra_deliveries * n for b, n in table.items()), 2)
            for price in (0, 3, Fraction(31, 4), 20, 98, 100):
                actual = sum(b.loss_gap(price) * n for b, n in table.items())
                self.assertEqual(actual, 196 - 2 * price)

    def test_saving_cannot_occupy_a_common_old_or_already_used_slot(self):
        # Artificial: one shared expensive delivery, one free slot at width 2.
        start = Counter({(LOW, study.Bin(0, 0, 0)): 1, (0, study.Bin(0, 0, 0)): 1})
        saving = (LOW, 2, 1)
        self.assertEqual(list(study.allocate(start, [saving, saving])), [])
        rows = list(study.allocate(start, [saving, (MID, 4, 1)]))
        self.assertEqual(len(rows), 2)
        self.assertEqual({max(b.extra_deliveries for b in t) for t in rows}, {1, 2})

    def test_repeated_switches_and_delivery_gains_are_different_events(self):
        self.assertEqual(self.result["histories_with_extra_delivery_by_minimum_switches"],
                         {"0": [1, 2], "1": [0, 2], "2": [0, 1], "3": [0, 0]})
        for table in self.tables:
            self.assertEqual(table[study.Bin(3, 0, 36)], 4)
            self.assertEqual(sum(n for b, n in table.items() if b.switches == 2), 1)

    def test_direction_ranges_cover_exact_ties_and_all_open_intervals(self):
        self.assertEqual(self.result["local_ties"], [3, 8, 10, 20])
        self.assertEqual(self.result["minimum_worse_minus_better"], 3)
        # At most two histories can offset switches with a recovered delivery.
        # The third saving is 2, smaller than any single switch.
        for x in (0, 1, 3, 4, 8, 9, 10, 17, 20, 21, 98, 100, 10000):
            for worse, same, better in study.directions(self.tables, x):
                self.assertTrue(6 <= worse <= 8)
                self.assertTrue(0 <= better <= 3)
                self.assertEqual(worse + same + better, 32)
        with self.assertRaises(ValueError):
            study.directions(self.tables, -1)

    def test_sign_reversal_is_a_joint_statement(self):
        self.assertEqual(self.result["batch_tie"], 98)
        self.assertEqual(self.result["scenarios"]["100"], {
            "batch_loss_gap": -4, "worse": [6, 8], "tied": [21, 24], "better": [1, 3]})
        at_tie = study.directions(self.tables, 98)
        self.assertEqual(at_tie, study.directions(self.tables, 100))
        self.assertIn((6, 23, 3), at_tie)
        self.assertNotIn((6, 25, 1), at_tie)
        self.assertIn((6, 25, 1), study.directions(self.tables, 20))

    def test_reweighting_at_100_reverses_exactly_for_extra_deliveries(self):
        data = self.result["drop_one_by_extra_deliveries_removed"]
        self.assertEqual(data["0"]["finite_tie"], [80, 99])
        self.assertEqual(data["1"]["finite_tie"], [176, 200])
        self.assertIsNone(data["2"]["finite_tie"])
        self.assertEqual(data["2"]["remaining_fee_gap"], [190, 202])
        for table in self.tables:
            flipped = 0
            for b, n in table.items():
                left = self.delta.at(100) - b.loss_gap(100)
                self.assertNotEqual(left, 0)
                self.assertEqual(left > 0, b.extra_deliveries > 0)
                flipped += n * (left > 0)
            self.assertIn(flipped, (1, 2))

    def test_stop_on_incomplete_or_changed_accounts(self):
        bad = deepcopy(self.raw)
        panel = bad["models"]["gemini-3.5-flash-lite"]
        panel["support"]["unknown"] = 1
        with self.assertRaises(ValueError):
            study.distributions(bad)
        panel["support"]["unknown"] = 0
        panel["game_bills"]["2-changed"]["procedure"][4] += 2
        with self.assertRaises(ValueError):
            study.distributions(bad)
