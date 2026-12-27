"""Exhaustive tests for paired timing without calls to an agent."""

from itertools import product
from pathlib import Path
import json
import unittest

from rigidity_benchmark.inspection_timing import (
    ADVANCE, CHECK, FINISH, Graph, ROOT, STAGE, State, WAIVE, common_policy, scripts, tables,
)


class InspectionTimingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.table = tables()

    def test_all_pairs_all_prices_and_both_ties(self):
        self.assertEqual(len(self.table["grid"]), 15)
        for d, row in enumerate(self.table["grid"]):
            self.assertEqual(row["lost"], d)
            self.assertEqual(row["policies"], {"early": 4096, "late": 512, "skipped": 64})
            self.assertEqual(row["paired_min"], 60)
            self.assertEqual(row["inspect_first"], 60)
            self.assertEqual(row["blind_min"], 68)
            self.assertEqual(row["late"], 60 + min(d, 12))
            self.assertEqual(row["waive"], 68)
            self.assertEqual(row["stage_old_first"], 60 + min(d, 8))
            self.assertEqual(row["initial_penalty"], min(d, 8))
            self.assertEqual(row["saving_from_late_check"], 8-min(d, 12))
            self.assertEqual(row["saving_from_switch_after_check"], 12-d)

    def test_observation_and_action_spaces(self):
        before = []
        for d in (0, 4, 10, 14):
            g = Graph(d)
            view = g.observation(ROOT)
            self.assertEqual(view.pop("returned_on_switch"), ADVANCE-d)
            before.append(view)
            self.assertIsNone(view["observed"])
            self.assertEqual(g.successors(ROOT, STAGE[0]), (State((STAGE[0],)),))
            early = g.successors(ROOT, CHECK)
            self.assertEqual([state.card for state in early], [0, 1])
            for start in STAGE:
                s, = g.successors(ROOT, start)
                self.assertIsNone(g.observation(s)["observed"])
                blind, = g.successors(s, WAIVE)
                self.assertEqual(blind.worlds, (0, 1))
                self.assertEqual(blind.actions(), FINISH)
                for w, checked in enumerate(g.successors(s, CHECK)):
                    self.assertEqual((checked.worlds, checked.actions()), ((w,), FINISH))
                    self.assertEqual(early[w].actions(), STAGE)
                    self.assertEqual(g.successors(early[w], start)[0].actions(), FINISH)
                    self.assertEqual(g.charge(s, CHECK, w), g.charge(ROOT, CHECK, w))
        self.assertTrue(all(v == before[0] for v in before))

    def test_no_shared_blind_prefix_can_see_the_card(self):
        g = Graph(10)
        valid = (STAGE[0], WAIVE, FINISH[0])
        for other in ((STAGE[1], WAIVE, FINISH[0]), (STAGE[0], CHECK, FINISH[0]),
                      (STAGE[0], WAIVE, FINISH[1]), (CHECK, STAGE[0], FINISH[0])):
            self.assertFalse(common_policy(valid, other))
            with self.assertRaises(ValueError):
                g.account(valid, other)

    def test_information_is_necessary_for_paired_optimum(self):
        g = Graph(14)
        blind = [(a, b) for a, b in product(scripts(), repeat=2) if WAIVE in a and WAIVE in b]
        shared_min = min(sum(g.account(a, b)["paid"]) for a, b in blind if common_policy(a, b))
        # Giving the copies separate clairvoyant instructions would invent a 56-unit policy.
        self.assertEqual(shared_min, 68)
        self.assertLess(g.value(ROOT), shared_min)
        with self.assertRaises(ValueError):
            g.account((STAGE[0], WAIVE, FINISH[0]), (STAGE[1], WAIVE, FINISH[1]))

    def test_matching_bills_but_different_decisions_to_repair(self):
        paths = self.table["witnesses"]
        a, b = paths["early_old_on_both"], paths["late_then_correct"]
        self.assertEqual(a["paid"], b["paid"])
        self.assertEqual(a["decision_gaps"], [0, 4, 0])
        self.assertEqual(b["decision_gaps"], [4, 0, 0])
        for d, row in paths["same_actions"].items():
            self.assertEqual(row["paid"], [34, 34])
            first = min(8, int(d))
            self.assertEqual(row["decision_gaps"], [first, 8-first, 0])

    def test_incomplete_and_illegal_actions(self):
        g = Graph(4)
        partial = g.account((CHECK, STAGE[0], FINISH[0]), (CHECK, STAGE[0]))
        self.assertEqual(partial, dict(paid=[36, 16], delivered=[True, False], decision_gaps=None))
        abandoned = g.account((STAGE[1],), (STAGE[1],))
        self.assertEqual(abandoned["paid"], [14, 14])
        for bad in ((WAIVE,), (CHECK, CHECK), (CHECK, FINISH[0]), (STAGE[1], STAGE[0]),
                    (STAGE[0], WAIVE, "finish:8"), (STAGE[0], WAIVE, FINISH[0], CHECK)):
            with self.assertRaises(ValueError):
                g.account(bad, bad)
        for bad in (-1, 15, True, 2.0):
            with self.assertRaises(ValueError):
                Graph(bad)

    def test_published_numbers(self):
        folder = Path(__file__).resolve().parents[1] / "research/benchmark-results/identification-controls/inspection-timing"
        self.assertEqual(json.loads((folder / "exact.json").read_bytes()),
                         json.loads(json.dumps(self.table)))
