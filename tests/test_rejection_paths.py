from unittest import TestCase

from rigidity_benchmark.rejection_paths import CURRENT, OLD, MATCHED_STATE, after_rejection


def sample(order=OLD, second_slot="w3"):
    def action(what, status, slot="w1", **rest):
        return {"action": what, "status": status, "state": {"workspace": slot}, **rest}
    prior = dict.fromkeys(MATCHED_STATE)
    prior.update({"trace_position": 0, "catalog_known": True, "minimum": {"additional_work": 6144}})
    repair = prior | {"turn": 3, "trace_position": 2, "workspace": "w1", "candidate": "wrong",
                      "actions_remaining": 8, "minimum": {"additional_work": 256, "actions": 2}}
    trace = [action(["materialize", OLD], "materialized"),
             action(["publish"], "rejected", reason="incorrect_release"),
             action(["reset"], "reset", None), action(["materialize", order], "materialized", second_slot)]
    return {"world": "changed", "states": [prior, repair], "result": {"trace": trace, "exact": False}}


class RejectionPathsTest(TestCase):
    def test_a_route_change_is_independent_of_an_order_change(self):
        self.assertEqual(after_rejection(sample())["response"], "repeat_moved")
        self.assertEqual(after_rejection(sample(CURRENT))["response"], "correct_moved")
        self.assertEqual(after_rejection(sample(OLD, "w1"))["response"], "repeat_same")
        e = sample()
        e["result"]["trace"].pop()
        self.assertEqual(after_rejection(e)["response"], "no_operation")

    def test_requires_observable_failure_and_separate_feasible_turn(self):
        e = sample()
        e["states"].pop()
        self.assertIsNone(after_rejection(e))
        for key, value in (("minimum", None), ("catalog_known", False), ("actions_remaining", 1)):
            e = sample()
            e["states"][1][key] = value
            self.assertIsNone(after_rejection(e))
        e = sample()
        e["result"]["trace"][1]["reason"] = "invalid_batch"
        self.assertIsNone(after_rejection(e))
