"""Independent checks using small artificial menus and the public v54 totals."""
import unittest
from collections import Counter, defaultdict
from copy import deepcopy
from itertools import product

from rigidity_benchmark import choice_displacement as cd


def observe(a, b):
    # o is the old order, m the same unique minimum. x and y are distinct
    # additions that both receive a discount. No empirical order IDs are used.
    return cd.Margins(a.count("o"), a.count("m"), a.count("x") + a.count("y"),
                      b.count("m"), sum(i == j for i, j in zip(a, b, strict=True)))


def actual(a, b):
    c = Counter(i + j for i, j in zip(a, b, strict=True))
    return cd.Flow(c["om"], c["ox"] + c["oy"], c["mm"], c["mx"] + c["my"],
                   c["xm"] + c["ym"], sum(c[i+j] for i in "xy" for j in "xy"),
                   c["xx"] + c["yy"])


class ArtificialTables(unittest.TestCase):
    def test_possible_and_impossible(self):
        for n in range(1, 4):
            truth = defaultdict(set)
            for a in product("omxy", repeat=n):
                for b in product("mxy", repeat=n):
                    truth[observe(a, b)].add(actual(a, b))
            for old, best, best_b, same in product(range(n + 1), repeat=4):
                if old + best > n:
                    continue
                m = cd.Margins(old, best, n-old-best, best_b, same)
                self.assertCountEqual(cd.possible(m), truth[m])
                self.assertCountEqual(cd.possible(m, 0), [x for x in truth[m] if x.old_to_best == 0])

    def test_discounted_repeat_can_hide_a_lost_minimum(self):
        # A and B agree once, on either m or x. Margins alone cannot tell.
        self.assertEqual(observe("omx", "xmy"), observe("omx", "myx"))
        self.assertNotEqual(actual("omx", "xmy"), actual("omx", "myx"))

    def test_union_bound_and_witnesses(self):
        used = set()
        for pair in product(product("omx", "om", "mx", "mx"), repeat=2):
            pa, fa, pb, fb = zip(*pair)
            f = observe(fa, fb)
            a = sum(i == "o" and j == "m" for i, j in zip(pa, fa))
            b = sum(i == "m" and j == "x" for i, j in zip(pb, fb))
            count = actual(pa, pb).old_to_best
            bound = cd.overlap_cap(f, a, b)
            self.assertLessEqual(count, bound)
            if count == bound == 1:
                used.add((a, f.best_b - f.same, b))
        self.assertEqual(used, {(1, 0, 0), (0, 1, 0), (0, 0, 1)})

    def test_invalid_inputs(self):
        for values in ((0, -1, 0, 0, 0), (1, 0, 0, 2, 0), (0, 1, 0, 0, 2), (True, 0, 0, 0, 0)):
            with self.assertRaises(ValueError):
                cd.Margins(*values)
        with self.assertRaises(ValueError):
            cd.overlap_cap(observe("x", "x"), 0, 0)
        with self.assertRaises(ValueError):
            cd.overlap_cap(cd.Margins(1, 0, 0, 0, 1), 0, 0)
        with self.assertRaises(ValueError):
            cd.possible(observe("m", "m"), -1)


class PublicReconciliation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = cd.load(cd.STUDY / "aggregates.json")
        cls.bill = next(r for r in cls.data["billing"]
                        if r["changed"] and tuple(r["widths"]) == cd.WIDE)
        cls.report = cd.synthesize()
        cls.result = cls.report["matched"]

    def test_offline_release_and_original_decision(self):
        self.assertEqual(self.report, cd.load(cd.RELEASE))
        self.assertEqual(self.report["tariff_pairs_checked"], 30)
        r = self.report["registered"]
        self.assertEqual((r["pairs"], r["slope_numerator"], r["denominator"]), (60, -4, 30))
        self.assertFalse(r["directional"])

    def test_arm_ambiguity_and_paired_solution(self):
        p, f = (self.result["arms"][k] for k in ("procedure", "facts"))
        self.assertEqual(self.result["opportunities"], 9)
        self.assertEqual([cd.Flow(**x) for x in p["arm_only"]], [
            cd.Flow(0, 2, 4, 2, 0, 1, 0), cd.Flow(1, 1, 3, 3, 0, 1, 1)])
        self.assertEqual(cd.Flow(**p["resolved"]), cd.Flow(0, 2, 4, 2, 0, 1, 0))
        self.assertEqual(cd.Flow(**f["resolved"]), cd.Flow(0, 3, 6, 0, 0, 0, 0))
        self.assertEqual(set(self.result["bound"].values()), {0})

    def test_price_paths(self):
        b = self.result["bills"]
        self.assertEqual(b["by_arm"], dict(procedure=dict(AA=139, AB=136, BA=151, BB=136),
                                             facts=dict(AA=138, AB=138, BA=141, BB=132)))
        self.assertEqual(b["procedure_added_at_a_discounted_in_b"], 1)
        self.assertEqual(b["price_first"], dict(price=-3, choice=6))
        self.assertEqual(b["choice_first"], dict(price=-6, choice=9))
        self.assertEqual(b["bridge"], dict(twice_repricing=-9, twice_selection=15, net=3))
        p, f = (self.result["arms"][k] for k in ("procedure", "facts"))
        self.assertEqual(p["work_change"], dict(old=-4, best=4, added=-3))
        self.assertEqual(f["work_change"], dict(old=-6, best=0, added=0))
        self.assertEqual((p["change_at_fixed_b"], f["change_at_fixed_b"]), (0, -6))

    def test_control_denominators_and_failure_costs(self):
        controls = self.report["controls"]
        self.assertEqual(sum(r["offers_per_arm"] for r in controls) + 2*9, 60)
        self.assertEqual([(r["changed"], r["widths"], r["facts"]["failure_work"],
                           r["four_delivered"]) for r in controls if r["facts"]["rejected"]],
                         [(False, [60, 110, 160], 12, 8), (True, [10], 16, 2)])
        self.assertEqual(controls[-1]["matched"]["procedure"]["exact_same"], 1)
        self.assertTrue(all(r[a]["optimal"] == r["offers_per_arm"]
                            for r in controls if r["widths"] == [1] for a in cd.ARMS))

    def test_partial_pair_and_duplicate_width(self):
        with self.assertRaisesRegex(ValueError, "four deliveries"):
            cd.summarize(self.data["cells"], dict(self.bill, complete=8))
        rows = deepcopy(self.data["cells"])
        next(r for r in rows if r["changed"] and r["width"] == 60)["width"] = 110
        with self.assertRaisesRegex(ValueError, "stratum"):
            cd.summarize(rows, self.bill)

    def test_no_discounts_inferred_from_price_alone(self):
        bill = deepcopy(self.bill)
        bill["arms"]["procedure"]["selected_discounted"] -= 1
        with self.assertRaisesRegex(ValueError, "categories"):
            cd.summarize(self.data["cells"], bill)

    def test_wrong_cross_price(self):
        bill = deepcopy(self.bill)
        bill["price_gaps"][0][1] += 1
        with self.assertRaisesRegex(ValueError, "cross-price"):
            cd.summarize(self.data["cells"], bill)

    def test_remove_one_witness(self):
        rows = deepcopy(self.data["cells"])
        next(r for r in rows if r["changed"] and r["width"] == 60
             and r["split"])["procedure"]["lower"] = 1
        with self.assertRaisesRegex(ValueError, "unique table"):
            cd.summarize(rows, self.bill)
