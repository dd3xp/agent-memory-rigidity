import unittest
from itertools import product

from rigidity_benchmark.catalog_opportunity import first_decision, inspected, measure
from rigidity_benchmark.repair_design import COHORTS, LEVELS, STUDY
from rigidity_benchmark.semantic_design import MAX_ACTIONS, WORLDS


class CatalogOpportunityTest(unittest.TestCase):
    def setUp(self):
        self.check = {"action": ["inspect_catalog"], "status": "catalog_inspected"}
        self.states = [{}, {"trace_position": 1, "turn": 2, "catalog_known": True,
                            "workspace": None, "candidate": "none", "actions_remaining": MAX_ACTIONS - 1}]

    def test_gate_precedes_outcome(self):
        self.assertTrue(inspected(self.states, [self.check]))
        self.assertTrue(inspected(self.states, [self.check, {"status": "rejected"}]))
        self.assertFalse(inspected([{}], [self.check]))
        self.assertFalse(inspected(self.states, [{"action": ["read", "w0/0"], "status": "read"}]))
        self.states[1]["workspace"] = "w1"
        with self.assertRaises(ValueError):
            inspected(self.states, [self.check])

    def test_same_decision_rescue_does_not_erase_initial_error(self):
        old = {"status": "materialized", "action": ["lookup", "replay_then_select"]}
        current = {"status": "materialized", "action": ["lookup", "select_then_replay"]}
        published = {"status": "published"}
        self.assertEqual(first_decision("changed", [old, current, published]), "wrong_published")
        self.assertEqual(first_decision("stable", [old]), "correct_unfinished")
        self.assertEqual(first_decision("changed", []), "no_operation")
        with self.assertRaises(ValueError):
            first_decision("changed", [published])

    def test_keep_unmatched_and_reject_duplicates_or_missing_assignments(self):
        rows = [{"cohort": h, "level": level, "world": w, "states": self.states,
                 "prefix": {"trace": [self.check]}}
                for h, level, w in product(range(1, COHORTS + 1), LEVELS, WORLDS)]
        rows[0]["states"] = [{}]
        report = {"study": STUDY, "mode": "model", "episodes": rows}
        result = measure(report)
        self.assertEqual(len(result["cells"]), 64)
        self.assertEqual(result["matched"], 63)
        self.assertEqual(result["outcomes_on_matched"]["changed"], {"no_operation": 63})
        with self.assertRaises(ValueError):
            measure(report | {"episodes": rows[1:]})
        with self.assertRaises(ValueError):
            measure(report | {"episodes": rows + [rows[0]]})
