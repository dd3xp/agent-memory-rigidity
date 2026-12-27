"""Check the proposed offline control through displayed codes and exhaustive choices."""

from collections import Counter
from copy import deepcopy
from itertools import product
import json
from unittest import TestCase

from rigidity_benchmark import pick_cheaper_additions as probe
from rigidity_benchmark import rank53_design as design


def displayed(family, changed, split, limit, neighbor):
    rows = probe.menu(family, changed, split, neighbor)
    job = design.base.display(family, rows, limit)
    offers = [job["options"][k] for k in "ABC"]
    triples = {}
    for selected in product(*offers):
        ids = tuple(item[0] for item in selected)
        delta = sum(item[1] for item in selected)
        bill = sum(item[2] for item in selected)
        triples[ids] = (delta, bill)
    return triples


def old_codes(family):
    by_group = design.base.encode(family, (0, 0, 0))
    return tuple(by_group[k] for k in "ABC")


class CheaperAdditionsTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = json.loads(probe.SOURCE.read_bytes())
        cls.designs = probe.enumerate_design(cls.plan)
        cls.checks = cls.designs["neighbor_5"]

    def test_two_price_displays_same_accepted_graph_and_matched_totals(self):
        for g, changed, neighbor in product(self.plan["schedule"], (False, True), (5, 7)):
            before = {}
            for w, bound in zip((1, 10, 60, 110, 160), g["limits"], strict=True):
                a, b = [displayed(g, changed, split, bound, neighbor) for split in (False, True)]
                self.assertEqual(len(a), 1728)
                self.assertEqual({k: v[0] for k, v in a.items()}, {k: v[0] for k, v in b.items()})
                valid = {k for k, v in a.items() if abs(v[0]) <= bound}
                self.assertEqual(len(valid), w)
                self.assertGreater(valid, set(before))
                for k in before:
                    self.assertEqual(before[k], (a[k], b[k]))
                before = {k: (a[k], b[k]) for k in valid}
                if w <= 10:
                    self.assertTrue(all(a[k] == b[k] for k in valid))
                else:
                    self.assertEqual(sum(a[k] != b[k] for k in valid), w-10)
                self.assertEqual(sum(a[k][1] for k in set(a)-valid), sum(b[k][1] for k in set(b)-valid))
                for error in {abs(a[k][0]) for k in valid}:
                    items = [k for k in valid if abs(a[k][0]) == error]
                    self.assertEqual(sum(a[k][1] for k in items), sum(b[k][1] for k in items))
                for table in (a, b):
                    bills = [table[k][1] for k in valid]
                    self.assertEqual(bills.count(min(bills)), 1)
                    self.assertEqual(table[old_codes(g)][1], 18 if changed else 12)

    def test_changing_regime_only_changes_prices_of_original_items(self):
        for family, split, neighbor in product(self.plan["schedule"], (False, True), (5, 7)):
            a, b = [probe.menu(family, c, split, neighbor) for c in (False, True)]
            self.assertEqual([x[1:] for x in a], [x[1:] for x in b])
            for left, right in zip(a, b, strict=True):
                self.assertEqual(left[0][0], right[0][0])
                self.assertEqual((left[0][1], right[0][1]), (4, 6))

    def test_numbers_of_cheaper_additions_and_fixed_behavior(self):
        self.assertEqual(self.designs["menu_width_combinations"], 120)
        for group, split in product(("stable", "repriced"), ("flat", "split")):
            rows = [r[split] for r in self.checks[group]]
            losses = [0, 8, 33, 58, 83] if split == "split" else [0, 8, 8, 8, 8]
            self.assertEqual([r["more_expensive"] for r in rows], losses if group == "repriced" else [0]*5)
            for r in rows:
                self.assertEqual(r["net"], r["gross_loss"]-r["gross_saving"])
                self.assertEqual(r["same_price"], 1)
                self.assertEqual(r["opportunities"], r["more_expensive"]+r["cheaper"]+1)
        for group in (self.checks["stable"], self.checks["repriced"]):
            for r in group:
                self.assertEqual(r["flat"]["net"], r["split"]["net"])
                self.assertEqual(r["flat"]["net"], r["old"]*r["solutions"]-r["feasible_sum"])
        self.assertEqual([r["flat"]["net"] for r in self.checks["repriced"]], [0, 12, -38, -88, -138])

    def test_opposite_gradients_with_identical_copying_and_expected_cost_gap(self):
        from fractions import Fraction
        rows = self.designs["neighbor_7"]["repriced"][1:]
        flat = [Fraction(r["flat"]["more_expensive"], r["solutions"]) for r in rows]
        split = [Fraction(r["split"]["more_expensive"], r["solutions"]) for r in rows]
        self.assertEqual(flat, [Fraction(1, w) for w in (10, 60, 110, 160)])
        self.assertEqual(split, [Fraction(k, w) for k, w in zip((1, 26, 51, 76), (10, 60, 110, 160))])
        self.assertTrue(all(a > b for a, b in zip(flat, flat[1:])))
        self.assertTrue(all(a < b for a, b in zip(split, split[1:])))
        for r in rows:
            for tariff in ("flat", "split"):
                col = r[tariff]
                self.assertEqual(col["net"], -r["solutions"]-2)
                self.assertEqual(col["gross_loss"]-col["gross_saving"], col["net"])
                self.assertEqual(col["old_count_gap"], r["solutions"]-1)
                self.assertEqual(r["old"]-r["best"], 4)
        self.assertTrue(all(r[t]["more_expensive"] == 0 for t in ("flat", "split")
                            for r in self.designs["neighbor_7"]["stable"]))

    def test_partial_copying_by_counting_all_pairs(self):
        # q=2/5. Each workflow choice gets three uniform tickets and the old one 2*w extra.
        g = self.plan["schedule"][1]
        old = old_codes(g)
        for split in (False, True):
            settings = self.designs["neighbor_7"]["repriced"]
            for r, bound in zip(settings, g["limits"], strict=True):
                bills = {k: p for k, (e, p) in displayed(g, True, split, bound, 7).items() if abs(e) <= bound}
                w = r["solutions"]
                weights = {k: 3+2*w*(k == old) for k in bills}
                self.assertEqual(sum(weights.values()), 5*w)
                losses, net = 0, 0
                for left, right in product(bills, repeat=2):
                    gap = bills[left]-bills[right]
                    signed = int(left == old and gap > 0)-int(right == old and gap < 0)
                    losses += weights[left]*signed
                    net += weights[left]*gap
                totals = r["split" if split else "flat"]
                self.assertEqual(losses, 2*w*totals["more_expensive"])
                self.assertEqual(net, 2*w*totals["net"])

    def test_reject_corrupt_numeric_input_and_mistaken_regime(self):
        p = deepcopy(self.plan)
        p["schedule"][0]["limits"][2] += 1
        with self.assertRaises(ValueError):
            probe.enumerate_design(p)
        with self.assertRaises(ValueError):
            probe.menu(self.plan["schedule"][0], "changed", False, 5)

    def test_new_numeric_families_are_checked_separately(self):
        new = design.build("e8"*32)
        self.assertNotEqual(new["schedule"], self.plan["schedule"])
        self.assertEqual(probe.enumerate_design(new), self.designs)
        for g in new["schedule"]:
            t = displayed(g, True, True, g["limits"][-1], 5)
            bills = Counter(p for e, p in t.values() if abs(e) <= g["limits"][-1])
            self.assertEqual(bills, {14: 1, 15: 1, 16: 78, 17: 3, 18: 1, 22: 76})
