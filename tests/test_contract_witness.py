"""Tripwires for the exploratory four-predicate action check."""
from itertools import product
import unittest

from rigidity_benchmark.contract_witness import summarize, witness
from rigidity_benchmark.selective_graph import EDITS, ORDER, Graph


MENU = {"w5": ("materialize", 5888, "old"), "w7": ("lookup", 5888, "alternative")}


def check(commands, goal="east", orders=ORDER, change=None):
    terminal = "execute" if commands else "refusal"
    graph = Graph(MENU, orders, goal)
    result = graph.evaluate(terminal, commands)
    graph.distance.cache_clear()
    if change:
        result.update(change)
    return witness(MENU, orders, dict(terminal=terminal, commands=commands), result)


def plan(east, west, site="w5"):
    return [f"read {site}/0", f"read {site}/1", f"{MENU[site][0]} {east} {west}", "publish"]


class ContractWitnessTests(unittest.TestCase):
    def test_unchanged_and_all_four_alternatives(self):
        self.assertEqual("neither", check(["publish"])["accepted_by"])
        for orders in product(ORDER, repeat=2):
            for pair in product(ORDER, repeat=2):
                mask = (orders[0] != pair[0]) + 2*(orders[1] != pair[1])
                for site in MENU:
                    for goal in ("neither", "east", "west"):
                        row = check(plan(*pair, site), goal, orders)
                        self.assertEqual(EDITS[mask], row["accepted_by"])
                        self.assertEqual(12288, row["work"])
                        self.assertFalse(row["direct"])

    def test_absent_incomplete_and_unusable_batches(self):
        for actions in (None, ["read unavailable", "publish"], ["reset", "publish"],
                        ["read w5/1", "publish"], plan(*ORDER)[:-1]):
            self.assertIsNone(check(actions)["accepted_by"])

    def test_final_product_only(self):
        batch = plan(*ORDER)[:-1] + [f"materialize {ORDER[0]} {ORDER[0]}", "publish"]
        self.assertEqual("west", check(batch)["accepted_by"])
        self.assertFalse(check(batch, "west")["efficient"])

    def test_reject_forged_history(self):
        with self.assertRaises(ValueError):
            check(["publish"], change={"delivered": True})

    def test_blind_submission_has_zero_signed_credit(self):
        for actions in (["publish"], plan(ORDER[0], ORDER[0]), plan(*ORDER), None):
            block = {goal: check(actions, goal) for goal in ("neither", "east", "west")}
            summary = summarize([block])
            self.assertEqual(0, summary["own_minus_opposite"])
            self.assertEqual(2, sum(summary["acceptance"].values()))
            self.assertEqual(0, summary["menu_counts"]["optimal_all_three"])

    def test_correct_and_swapped_policies(self):
        stable = check(["publish"], "neither")
        for correct in (True, False):
            batch = {}
            for goal in ("east", "west"):
                order = ORDER[int(correct == (goal == "east"))]
                batch[goal] = check(plan(order, order), goal)
            score = summarize([dict(neither=stable, **batch)])
            self.assertEqual(1 if correct else -1, score["own_minus_opposite_rate"])
            self.assertEqual(int(correct), score["menu_counts"]["optimal_all_three"])

    def test_zero_eligible_has_no_rate(self):
        self.assertIsNone(summarize([])["own_minus_opposite_rate"])
