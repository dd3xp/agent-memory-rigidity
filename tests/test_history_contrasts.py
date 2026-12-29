"""Independent checks of legal rewrites, history units and matched endpoints."""
import json
from pathlib import Path
from itertools import product
from unittest import TestCase

from research.paper.exchange_guard import exchanges, landscape
from research.paper.history_contrasts import calculate, interval, sign_test
from rigidity_benchmark import awm64_design as design
from rigidity_benchmark import openness47_design as jobs


def search(cost, start, end, limit):
    """Tiny exhaustive path oracle, independent of the bottleneck recurrence."""
    if start == end:
        return 1
    return sum(search(cost, v, end, limit) for v, c in cost.items()
               if c < cost[start] and exchanges(start, v) <= limit)


class CounterfactualTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.x = calculate()

    def test_release(self):
        path = Path(__file__).resolve().parents[1] / "research/paper/transfer-checks.json"
        self.assertEqual(self.x, json.loads(path.read_bytes()))
        clean = self.x["complete"]["both_stable"]
        for key, total in (("common_stable", 94), ("harm", 16), ("benefit", 0)):
            self.assertEqual(sum(cell[key] for cell in clean.values()), total)

    def test_every_graph(self):
        for group in design.replica()["schedule"]:
            a, b = (jobs.display(bits, group["names"]) for bits in (jobs.A, jobs.B))
            for w in (2, 8, 16):
                cost = jobs.feasible(jobs.task(group, item={"changed": True, "width": w}))
                got = landscape(cost, a, b)
                self.assertEqual(search(cost, a, b, 1), got["one_swap_chains"])
                r = got["min_exchange_radius"]
                self.assertEqual(search(cost, a, b, r - 1), 0)
                self.assertGreater(search(cost, a, b, r), 0)

    def test_equal_cost_does_not_allow_a_step(self):
        result = landscape({"1100": 3, "1010": 3, "0011": 2}, "1100", "0011")
        self.assertEqual(result["one_swap_chains"], 0)
        self.assertEqual(result["min_exchange_radius"], 2)
        with self.assertRaises(ValueError):
            exchanges("1100", "1000")

    def test_bootstrap_against_resampling(self):
        totals = sorted(map(sum, product([-1, 0, 0, 2], repeat=4)))
        self.assertEqual(interval({-1: 1, 0: 2, 2: 1})["percentile95_numerators"],
                         [totals[6], totals[249]])
        self.assertEqual(interval({1: 2})["percentile95_numerators"], [2, 2])
        self.assertEqual(sign_test(9, 1), 22 / 1024)

    def test_scope_and_savings(self):
        x = self.x["complete"]
        self.assertEqual(x["excess_old"]["percentile95_numerators"], [7, 29])
        self.assertEqual(x["excess_old"]["n"], 32)
        rows = list(x["swap_check"].values())
        for k, t in (("joint", 94), ("optimal_to_old", 17), ("cost", 202),
                     ("corrected_cost", 154), ("saved_on_switches", 48)):
            self.assertEqual(sum(row[k] for row in rows), t)
        self.assertEqual(self.x["geometry"]["8"]["radius"], {"1": 22, "2": 10})
        self.assertEqual(self.x["geometry"]["16"]["radius"], {"1": 32})
        self.assertEqual(self.x["geometry"]["1"]["radius"], {})
        self.assertEqual(self.x["partial"]["methods"]["procedure"]["old_bounds"], [0, 1])

    def test_two_distinct_endpoints(self):
        x = self.x["placement"]
        self.assertEqual(x["main"]["sum"], 8)
        self.assertEqual(x["interaction"]["distribution"], {"0": 26, "1": 10})
        self.assertEqual([r["interaction"]["sum"] for r in x["controls"].values()], [5, 5])
        self.assertEqual((x["joint_saving"], x["total_saving"]), (84, 98))

    def test_routing_ablation(self):
        for arm, expected in [("facts", [20, 0, 2724]), ("note", [4, 12, 2720])]:
            self.assertEqual([sum(r[arm][k] for r in self.x["fees"].values())
                              for k in ("service", "routing", "paid")], expected)
