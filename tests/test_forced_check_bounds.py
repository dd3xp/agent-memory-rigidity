"""Check support without the main forward recursion. Only public, prior studies."""

from itertools import combinations, product
import json
import unittest

from rigidity_benchmark import forced_check_bounds as b


def brute_bounds(menus, k, constrained):
    exact = {}
    for subset in combinations(menus, k):
        for optimal in product([True, False], repeat=k):
            lows, highs = [], []
            for menu, best in zip(subset, optimal, strict=True):
                prices = menu.restricted if constrained else menu.all_prices
                legal = [x for x in prices if (x == min(menu.all_prices)) == best]
                if not legal:
                    break
                lows.append(menu.original - max(legal))
                highs.append(menu.original - min(legal))
            else:
                count = sum(optimal)
                lo, hi = exact.get(count, (sum(lows), sum(highs)))
                exact[count] = [min(lo, sum(lows)), max(hi, sum(highs))]
    return exact


class BoundsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = b.summary()

    def test_independent_extrema(self):
        for source, method, prefix in ((b.lookup, b.gate, "gate-"), (b.timing, b.assigned, "assigned-")):
            plan = json.loads((b.BASE/source.STUDY/"plan.json").read_bytes())
            for key, cell in self.results["cells"].items():
                if not key.startswith(prefix):
                    continue
                menus = method(plan, key)
                for label in ("all_deliveries", "restricted_deliveries"):
                    by_count = {r["optimal_after"]: r["saving"] for r in cell[label]}
                    self.assertEqual(by_count, brute_bounds(menus, cell["edited"], label.startswith("restricted")))

    def test_exact_support_on_small_instance(self):
        menus = [b.Menu(20, 24, (24, 25-i, 13), (25-i, 13)) for i in range(6)]
        for k in range(7):
            expected = set()
            for subset in combinations(menus, k):
                for values in product(*(m.all_prices for m in subset)):
                    expected.add((values.count(13), 20*k-sum(values)))
            self.assertEqual(expected, b.support(menus, k, False))

    def test_tie_depends_on_integer_support(self):
        points = {(0, -4), (0, 4)}
        [report] = b.describe(points, 1)
        self.assertFalse(report["tie_possible"] or report["can_tie_facts"])

    def test_assigned_low(self):
        cell = self.results["cells"]["assigned-4"]
        self.assertEqual(cell["edited"], 5)
        self.assertEqual(cell["actual_gap"], 12)
        self.assertEqual(cell["saving_if_kept"], -20)
        ranges = cell["all_deliveries"]
        self.assertEqual(ranges[4]["saving"], [-26, 12])
        self.assertEqual(ranges[3]["saving"], [-72, 4])
        self.assertTrue(ranges[4]["can_tie_facts"])
        self.assertEqual(ranges[5]["gap_to_facts"], [-8, -8])
        self.assertEqual([r["optimal_after"] for r in ranges if r["must_save"]], [5])
        self.assertEqual(cell["restricted_deliveries"][4]["saving"], [-6, 12])

    def test_construct_opposite_outcomes_on_same_omissions(self):
        # Five waivers cost 340. Four forced decisions finish optimally.
        # Both fifth completions are legal, keeping the prepaid stable ticket.
        common = 4*64
        cheap_error = 34+34+4
        bad_error = 34+48+4+4
        self.assertEqual([340-common-error for error in (cheap_error, bad_error)], [12, -6])

    def test_stable_and_expensive_controls(self):
        for key in ("gate-stable-2", "gate-changed-14", "assigned-10"):
            item = self.results["cells"][key]
            self.assertTrue(all(r["saving"][1] < 0 for r in item["all_deliveries"]))
        stable = self.results["cells"]["gate-stable-2"]
        self.assertEqual([r["optimal_after"] for r in stable["restricted_deliveries"]], [0])

    def test_lower_fee_but_unequal_quotes(self):
        low = self.results["cells"]["gate-changed-2"]
        self.assertTrue(all(r["must_save"] for r in low["restricted_deliveries"]))
        self.assertEqual(low["all_deliveries"][0]["saving"], [-10, 36])
        self.assertEqual(low["restricted_deliveries"][0]["saving"], [4, 36])
        self.assertEqual(low["all_deliveries"][1]["saving"][0], 2)

    def test_reproduce(self):
        self.assertEqual(self.results, json.loads((b.FOLDER/"bounds.json").read_bytes()))
