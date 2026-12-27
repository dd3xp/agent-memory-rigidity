"""Independent action-by-action enumeration for the v56 structural check."""

from collections import Counter
from itertools import product
import unittest

from rigidity_benchmark import schedule56_design as d
from rigidity_benchmark import schedule56_policy_counts as p
from rigidity_benchmark.schedule56_score import trace


def action_list(env):
    schedule = d.tariff(env)
    yield dict(action="book_standing")
    for price, copies in sorted(Counter(schedule.rates(env[-1])).items()):
        for copy in range(1, copies+1):
            yield dict(action="book_alternative", rate=price, ordinal=copy)


class PolicyGraph(unittest.TestCase):
    def test_enumerate_legal_bookings_through_the_frozen_scorer(self):
        for cell in d.EARLY:
            options = []
            for sale in (True, False):
                env = (*cell, sale)
                rows = [trace(env, "ABCDEF", dict(action="lookup"), a) for a in action_list(env)]
                self.assertEqual(len({tuple(x[0] for x in r["events"][-6:]) for r in rows}), cell[1]+1)
                options.append([r["work"] for r in rows])
            t = cell[-1]
            cheap = tied = 0
            for sale, regular in product(*options):
                difference = t*(sale-18)+(4-t)*(regular-18)
                cheap += difference < 0
                tied += difference == 0
            row, _ = p.solutions(cell)
            self.assertEqual((cheap, tied), (row["cheaper"], row["tied_excluding_direct"]))

    def test_charge_vectors_and_options_are_different(self):
        table = p.audit()
        self.assertEqual(table["strategies_checked"], 418896)
        self.assertEqual(len(table["common_charge_vectors"]), 25)
        self.assertEqual([r["cheaper"] for r in table["voluntary"] if r["tickets"] == 3],
                         [32, 38, 242, 248])
        for row in table["supplied"]:
            self.assertEqual(row["distinct_bills"], 8)
            self.assertEqual(row["cheaper_bills"], [16, 17])

    def test_regular_fallback_and_tie(self):
        small, labels = p.solutions(("optional", 40, 2, True, 3))
        self.assertEqual(small["cheaper_if_regular_fallback"], 2)
        self.assertEqual(small["tied_excluding_direct"], 30)
        self.assertIn((17, 21), labels)
        self.assertEqual([(v["sale"], v["regular"]) for v in small["cheaper_vectors"]],
                         [(16, 20), (16, 21), (17, 20)])

    def test_do_not_mix_assigned_and_voluntary_actions(self):
        with self.assertRaises(ValueError):
            p.supplied(d.EARLY[0])
        with self.assertRaises(ValueError):
            p.solutions(d.LATE[0])
