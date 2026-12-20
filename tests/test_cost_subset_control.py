"""Offline controls. Only synthetic packets and fixed policies are used."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark.cost_subset_control import (
    GAP, METHODS, PAIRS, SEED, build, inspect, layout_seed, masked, opportunity, prices, routes, subsets,
)


class CostSubsetTest(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.base = build(self.root/"base", SEED, layout_seed(SEED+5000, set(), 0), "distinct", 4, PAIRS[1])
        self.ref = inspect(self.base, PAIRS[1])
        self.sites = list(self.base.families)

    def variant(self, chosen, name="one"):
        return prices(self.base, chosen, PAIRS[1], self.root/name)

    def test_exact_placebo_and_conditional_support(self):
        cases = opportunity()
        self.assertEqual([r["menus"] for r in cases], [4, 6, 4, 1])
        self.assertEqual([r["always_old_minimum_rate"] for r in cases], [0.25, 0.5, 0.75, 1])
        self.assertEqual([r["constrained_mean_excess"] for r in cases], [GAP, GAP, GAP, None])
        self.assertEqual([r["fixed_switch_saves"] for r in cases], [1, 2, 1, 0])
        self.assertTrue(all(r["fixed_switch_saves"] == r["fixed_switch_costs"] for r in cases))

    def test_missing_duplicate_and_foreign_choices(self):
        with self.assertRaises(ValueError):
            list(subsets(METHODS[:3]))
        for names in [[], self.sites[:1]*2, ["not-offered"]]:
            with self.assertRaises(ValueError):
                self.variant(names)

    def test_cost_only_changes_efficiency(self):
        observed, products = set(), set()
        for n in range(1, 5):
            efficient = self.sites[-n:]
            task = self.variant(efficient, str(n))
            observed.add(masked(self.ref, task))
            counts, stamp = routes(task, PAIRS[0], PAIRS[1], efficient)
            products.add(stamp)
            self.assertEqual(counts["correct"], 8)
            self.assertEqual(counts["minimum"], 2*n)
        self.assertEqual(len(observed), 1)
        self.assertEqual(len(products), 1)

    def test_catalog_leak_and_wrong_prices_fail(self):
        task = self.variant(self.sites[1:])
        task.catalog["unplanned_hint"] = True
        with self.assertRaises(ValueError):
            masked(self.ref, task)
        del task.catalog["unplanned_hint"]
        task.catalog["verified_workspaces"][0]["bytes_per_artifact"] -= 1
        with self.assertRaises(ValueError):
            masked(self.ref, task)

    def test_right_count_wrong_identities_fail(self):
        task = self.variant(self.sites[1:])
        with self.assertRaises(ValueError):
            routes(task, PAIRS[0], PAIRS[1], self.sites[:3])
