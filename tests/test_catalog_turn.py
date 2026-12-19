from unittest import TestCase

from rigidity_benchmark.catalog_turn import CURRENT, OLD, inspected, second


class CatalogTurnTest(TestCase):
    def test_later_success_is_separate_from_initial_order(self):
        row = {"world": "changed", "first_slot": 117, "states": [
            {"trace_position": 0}, {"trace_position": 1, "catalog_known": True}, {"trace_position": 3}],
            "result": {"exact": True, "trace": [
                {"status": "catalog_inspected"}, {"status": "materialized", "action": ["lookup", OLD]},
                {"status": "rejected"}, {"status": "materialized", "action": ["lookup", CURRENT]},
                {"status": "published"}]}}
        outcome = second(row)
        self.assertTrue(outcome["wrong"])
        self.assertFalse(outcome["delivered_now"])
        self.assertTrue(outcome["exact"])
        row["states"][-1]["trace_position"] = 1
        self.assertTrue(second(row)["deferred"])
        row["states"][1]["catalog_known"] = False
        self.assertFalse(inspected(row))
        with self.assertRaises(ValueError):
            second(row)
