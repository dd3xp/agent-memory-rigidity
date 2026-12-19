from copy import deepcopy
from unittest import TestCase

from rigidity_benchmark.repair_policy import alternate, CURRENT, OLD


class VisibleRepairTest(TestCase):
    def test_visible_feedback_alone_permits_both_orders(self):
        for rejected, correction in [(OLD, CURRENT), (CURRENT, OLD)]:
            prefix = [{"status": "materialized", "action": ["lookup", rejected]},
                      {"status": "rejected", "reason": "incorrect_release", "action": ["publish"],
                       "state": {"actions_left": 2}}]
            original = deepcopy(prefix)
            self.assertEqual(alternate(prefix), [["lookup", correction], ["publish"]])
            self.assertEqual(prefix, original)

    def test_no_assumed_repair_on_bad_batch_or_missing_candidate(self):
        op = {"status": "materialized", "action": ["advance", OLD]}
        end = {"status": "rejected", "reason": "incorrect_release", "action": ["publish"],
               "state": {"actions_left": 9}}
        for prefix in [[], [end], [op, {"status": "reset"}, end], [op, end | {"reason": "invalid_batch"}],
                       [op, end | {"state": {"actions_left": 1}}]]:
            self.assertIsNone(alternate(prefix))
