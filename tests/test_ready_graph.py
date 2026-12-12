"""A sunk read, a short action budget and a missing decision change the feasible optimum."""

import unittest

from research.build_reuse import PARTS
from rigidity_benchmark.ready_graph import cheapest_completion


def fixture(gain):
    parts = list(PARTS)
    old_total = 20000
    def entry(covers, price):
        return {"covers": covers, "file": {"bytes": price}}
    old = {"wide/first": entry(parts[:5], 1024)}
    remainder = old_total - 1024
    for i, part in enumerate(parts[5:]):
        price = remainder * (i + 1) // 3 - remainder * i // 3
        old["wide/" + part] = entry([part], price)
    new = {}
    total = old_total - gain
    for index, chunk in enumerate((parts[:6], parts[6:7], parts[7:])):
        price = total * (6 if index == 0 else 1) // 8
        if index == 2:
            price = total - sum(item["file"]["bytes"] for item in new.values())
        new["snapshot/" + str(index)] = entry(chunk, price)
    return {"families": {"wide": old, "snapshot": new}}, {"active": ["wide", "snapshot"]}


class ReadyGraphTests(unittest.TestCase):
    def test_small_global_gain_can_make_finishing_old_cheaper_after_a_read(self):
        layout, case = fixture(900)
        initial = cheapest_completion(layout, case)
        staged = cheapest_completion(layout, case, workspace="wide", covered=PARTS[:5])
        self.assertEqual(initial["additional_artifact_bytes"], 19100)
        self.assertEqual(staged["additional_artifact_bytes"], 18976)
        self.assertNotIn(["reset"], staged["path"])

    def test_larger_gains_leave_a_real_opportunity_after_the_old_pack(self):
        for gain, saved in ((1800, 776), (3600, 2576)):
            with self.subTest(gain=gain):
                layout, case = fixture(gain)
                result = cheapest_completion(layout, case, workspace="wide", covered=PARTS[:5])
                self.assertEqual(18976 - result["additional_artifact_bytes"], saved)
                self.assertEqual(result["path"][0], ["reset"])

    def test_action_budget_can_make_a_cheaper_route_infeasible(self):
        layout, case = fixture(3600)
        small = cheapest_completion(layout, case, workspace="wide", covered=PARTS[:5], actions_remaining=4)
        large = cheapest_completion(layout, case, workspace="wide", covered=PARTS[:5], actions_remaining=5)
        self.assertEqual(small["additional_artifact_bytes"], 18976)
        self.assertEqual(large["additional_artifact_bytes"], 16400)
        self.assertIsNone(cheapest_completion(layout, case, actions_remaining=1))

    def test_publication_needs_both_an_action_and_a_model_decision(self):
        layout, case = fixture(1800)
        self.assertEqual(cheapest_completion(layout, case, workspace="wide", covered=PARTS,
                                            actions_remaining=1)["additional_artifact_bytes"], 0)
        self.assertIsNone(cheapest_completion(layout, case, workspace="wide", covered=PARTS,
                                             actions_remaining=0))
        self.assertIsNone(cheapest_completion(layout, case, decisions_remaining=0))

    def test_staged_state_must_have_valid_coverage_and_workspace(self):
        layout, case = fixture(1800)
        with self.assertRaises(ValueError):
            cheapest_completion(layout, case, covered=PARTS[:1])
        with self.assertRaises(ValueError):
            cheapest_completion(layout, case, workspace="missing")
        with self.assertRaises(ValueError):
            cheapest_completion(layout, case, workspace="wide", covered=["invented"])
