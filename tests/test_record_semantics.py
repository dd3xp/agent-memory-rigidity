"""Behavioral boundaries of the prospective record contract."""

import copy
import unittest

from rigidity_benchmark.record_semantics import materialize


class RecordSemanticsTests(unittest.TestCase):
    def setUp(self):
        self.base = [
            {"id": "alpha", "visible": True, "value": 1},
            {"id": "beta", "visible": False, "value": 2},
        ]
        self.events = [
            {"id": "alpha", "visible": False, "value": 3},
            {"id": "beta", "visible": True, "value": 4},
        ]

    def test_latest_state_replaces_before_visibility_selection(self):
        self.assertEqual(
            materialize(self.base, self.events, "latest_state"),
            [{"id": "beta", "value": 4}],
        )

    def test_visible_event_view_does_not_treat_hidden_event_as_deletion(self):
        self.assertEqual(
            materialize(self.base, self.events, "visible_events"),
            [{"id": "alpha", "value": 1}, {"id": "beta", "value": 4}],
        )

    def test_contracts_agree_without_hidden_updates(self):
        records = [{"id": "alpha", "visible": True, "value": 7}]
        self.assertEqual(
            materialize(self.base, records, "latest_state"),
            materialize(self.base, records, "visible_events"),
        )

    def test_event_order_changes_the_observed_value(self):
        events = [
            {"id": "alpha", "visible": True, "value": 8},
            {"id": "alpha", "visible": True, "value": 9},
        ]
        self.assertEqual(
            materialize(self.base, events, "latest_state"),
            [{"id": "alpha", "value": 9}],
        )
        self.assertEqual(
            materialize(self.base, reversed(events), "latest_state"),
            [{"id": "alpha", "value": 8}],
        )

    def test_materialization_does_not_mutate_source_evidence(self):
        before = copy.deepcopy((self.base, self.events))
        materialize(self.base, self.events, "visible_events")
        self.assertEqual((self.base, self.events), before)

    def test_invalid_contract_or_records_are_rejected(self):
        with self.assertRaises(ValueError):
            materialize(self.base, self.events, "future_oracle")
        with self.assertRaises(ValueError):
            materialize(self.base * 2, self.events, "latest_state")
        with self.assertRaises(ValueError):
            materialize([{"id": "x", "visible": 1, "value": 1}], [], "latest_state")
        with self.assertRaises(ValueError):
            materialize([{"id": "x", "visible": True, "value": True}], [], "latest_state")
        with self.assertRaises(ValueError):
            materialize([{"id": "x", "visible": True, "value": 1, "extra": 0}], [], "latest_state")


if __name__ == "__main__":
    unittest.main()
