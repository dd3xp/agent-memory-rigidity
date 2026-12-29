"""Check the greedy tie envelope against a direct recursive search."""
import json
from pathlib import Path
from unittest import TestCase

from research.paper.descent import calculate, descent, summarize
from rigidity_benchmark import awm64_design as design
from rigidity_benchmark import openness47_design as jobs


def explore(cost, current, greedy=False):
    selected = {i for i, bit in enumerate(current) if bit == "1"}
    children = []
    for other in cost:
        candidate = {i for i, bit in enumerate(other) if bit == "1"}
        if cost[other] < cost[current] and len(selected ^ candidate) == 2:
            children.append(other)
    if not children:
        return {(cost[current], 0)}
    floor = min(cost[u] for u in children)
    return {(bill, n + 1) for u in children if not greedy or cost[u] == floor
            for bill, n in explore(cost, u, greedy)}


class DescentTests(TestCase):
    def test_all_starts_and_orders(self):
        for group in design.replica()["schedule"]:
            for w in jobs.WIDTHS:
                cost = jobs.feasible(jobs.task(group, item={"changed": True, "width": w}))
                for a in cost:
                    oracle = min(explore(cost, a))
                    greedy = explore(cost, a, greedy=True)
                    actual = descent(cost, a)
                    self.assertEqual((actual["reachable"], actual["steps"]), oracle)
                    self.assertEqual(actual["best"], min(greedy)[0])
                    self.assertEqual(actual["worst"], max(greedy)[0])
                    self.assertEqual(descent(dict(reversed(list(cost.items()))), a), actual)

    def test_equal_price_is_not_a_step(self):
        self.assertEqual(descent({"10": 1, "01": 1}, "10"),
                         dict(steps=0, best=1, worst=1, reachable=1))

    def test_tied_first_moves_can_stop_at_different_prices(self):
        # Only 01100 shares an item with 00110. The tied move to 10001 gets stuck.
        cost = {"11000": 8, "01100": 6, "10001": 6, "00110": 4}
        self.assertEqual(descent(cost, "11000"),
                         dict(steps=2, best=4, worst=6, reachable=4))

    def test_subset_and_edge_cases(self):
        rows = [dict(old=8, target=2, steps=2, reachable=2, best=2, worst=k) for k in (2, 4, 6)]
        self.assertEqual(summarize(rows, 0, 10)["residual_bounds"], [10, 10])
        self.assertEqual(summarize(rows, 2, 10)["residual_bounds"], [-2, 4])
        with self.assertRaises(ValueError):
            summarize(rows, 4, 10)

    def test_released_bounds(self):
        result = calculate()
        self.assertEqual(result["residual_bounds"], [58, 106])
        self.assertEqual(result["changed"]["8"]["shortest_to_optimum"], {"3": 11, "4": 11})
        self.assertEqual(result["changed"]["8"]["greedy_some_tie_only"], 2)
        self.assertEqual(result["changed"]["16"]["greedy_all_ties"], 32)
        self.assertEqual(result["changed"]["2"]["greedy_never"], 32)
        source = Path(__file__).resolve().parents[1] / "research/paper/descent.json"
        self.assertEqual(result, json.loads(source.read_bytes()))
