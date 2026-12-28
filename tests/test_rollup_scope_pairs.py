"""Constructed behavior only. The candidate design has no network path."""
from itertools import product
from math import comb
from unittest import TestCase

from rigidity_benchmark import openness47_design as geom
from rigidity_benchmark import rollup_scope_pairs as scope
from rigidity_benchmark.awm64_design import replica
from rigidity_benchmark.price44_request import execute_plan


class MaterialPairs(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sheet = replica()["schedule"]
        cls.actions = {}
        for i, group in enumerate(cls.sheet):
            for price, changed in scope.PRICES.items():
                job = geom.task(group, item=dict(width=2, changed=changed))
                for code, plan in (("old", geom.A), ("other", geom.B), ("bad", "0000000")):
                    bits = geom.display(plan, group["names"])
                    cls.actions[i, price, code] = execute_plan(job, bits, "submitted")
                cls.actions[i, price, "absent"] = execute_plan(job, None, "invalid")
                cls.actions[i, price, "unknown"] = None

    def panels(self, strategy):
        return {i: {(p, a, l): self.actions[i, p, strategy(i, p, a, l)] for p, a, l in scope.CELLS}
                for i in range(32)}

    def score(self, strategy):
        return scope.evaluate(self.panels(strategy))

    def test_same_switch_saves_money_then_costs_money(self):
        def policy(i, p, a, l):
            return "old" if a == "procedure" and l == "method" else "other"
        result = self.score(policy)
        self.assertEqual((result["assigned"], result["observed"], result["histories"]), (576, 576, 32))
        self.assertEqual(result["stable_by_changed"]["procedure"]["1"]["1"], 32)
        for price, sign in (("stable", -1), ("changed", 1)):
            view = result["by_price"][price]
            pair = view["arms"]["procedure"]["pairs"]["method_minus_record"]
            self.assertEqual(pair["left_extra_cost"], sign*384)
            self.assertEqual((pair["joint"], pair["left_only_old"], pair["right_only_old"]), (32, 32, 0))
            main = view["vs_facts"]["procedure"]
            self.assertEqual(main["old_count_bounds"], [32, 32])
            self.assertEqual(main["adjusted"], 4/2**32 if sign == 1 else None)
            self.assertEqual(main["worst_adjusted"], main["adjusted"])

    def test_rejection_is_not_saving_and_has_a_bill(self):
        def policy(i, p, a, l):
            if a != "procedure" or l != "record":
                return "old"
            return "bad" if i < 8 else "old"
        view = self.score(policy)["by_price"]["changed"]
        active = view["arms"]["procedure"]
        pair = active["pairs"]["method_minus_record"]
        self.assertEqual((pair["joint"], pair["left_extra_cost"]), (24, 0))
        self.assertEqual(pair["transitions"]["old"]["rejected"], 8)
        self.assertGreater(active["labels"]["record"]["rejected_cost"], 0)
        self.assertIsNone(view["vs_facts"]["procedure"]["adjusted"])
        self.assertEqual(view["vs_facts"]["procedure"]["old_count_bounds"], [0, 8])

    def test_no_price_if_no_joint_deliveries(self):
        def policy(i, p, a, l):
            return "absent" if l == "method" else "other"
        row = self.score(policy)["by_price"]["changed"]
        pair = row["arms"]["facts"]["pairs"]["method_minus_record"]
        self.assertIsNone(pair["left_extra_cost"])
        self.assertIsNone(row["vs_facts"]["procedure"]["total"])
        self.assertEqual(row["vs_facts"]["procedure"]["worst_adjusted"], 1)
        self.assertEqual(pair["transitions"]["absent"]["other"], 32)

    def test_a_generic_response_to_category_also_changes_facts(self):
        policy = lambda i, p, a, l: "old" if l == "method" and i < 15 else "other"
        row = self.score(policy)["by_price"]["changed"]
        for arm in scope.MATERIALS:
            pair = row["arms"][arm]["pairs"]["method_minus_record"]
            self.assertEqual(pair["left_extra_cost"], 180)
        self.assertEqual(row["vs_facts"]["awm_rule"]["counts"]["0"], 32)
        self.assertEqual(row["vs_facts"]["procedure"]["total"], 0)

    def test_harm_and_rescue_can_overlap_or_disagree_with_identical_margins(self):
        def make(offset):
            def policy(i, p, a, l):
                if a == "procedure" and l == "neutral" and i < 8:
                    return "old"
                if a == "awm_rule" and l == "method" and offset <= i < offset+8:
                    return "old"
                return "other"
            return self.score(policy)["by_price"]["changed"]
        coincident, separate = make(0), make(8)
        self.assertEqual(coincident["arms"], separate["arms"])
        self.assertEqual(coincident["neutral_directions"]["1"]["1"], 8)
        self.assertEqual(separate["neutral_directions"]["1"]["1"], 0)

    def test_paired_material_effect_needs_all_four_deliveries(self):
        def policy(i, p, a, l):
            if (a, l) == ("facts", "method") and i < 10:
                return "absent"
            return "old" if a == "procedure" and l == "method" and i < 10 else "other"
        row = self.score(policy)["by_price"]["changed"]
        self.assertEqual(row["arms"]["procedure"]["pairs"]["method_minus_record"]["left_only_old"], 10)
        self.assertEqual(row["vs_facts"]["procedure"]["four_delivered"], 22)
        self.assertEqual(row["vs_facts"]["procedure"]["total"], 0)

    def test_disagreement_is_not_a_change_in_average_bills(self):
        def policy(i, p, a, l):
            return "old" if a == "procedure" and ((i < 16) == (l == "method")) else "other"
        row = self.score(policy)["by_price"]["changed"]
        pair = row["arms"]["procedure"]["pairs"]["method_minus_record"]
        self.assertEqual((pair["left_only_old"], pair["right_only_old"], pair["left_extra_cost"]), (16, 16, 0))
        self.assertEqual(row["vs_facts"]["procedure"]["adjusted"], 1)

    def test_missing_response_anywhere_withholds_tests(self):
        def policy(i, p, a, l):
            if (i, p, a, l) == (0, "stable", "facts", "neutral"):
                return "unknown"
            return "old" if a == "procedure" and l == "method" else "other"
        out = self.score(policy)
        self.assertEqual(out["observed"], 575)
        counts = out["by_price"]["stable"]["arms"]["facts"]["labels"]["neutral"]["counts"]
        self.assertEqual((counts["unknown"], counts["absent"]), (1, 0))
        self.assertIsNone(out["by_price"]["changed"]["vs_facts"]["procedure"]["adjusted"])

    def test_sensitivity_reverses_a_naive_threshold(self):
        def policy(i, p, a, l):
            if a == "procedure" and l == "method":
                if i == 7:
                    return "absent"
                if i < 7:
                    return "old"
            return "other" if i != 7 or a != "procedure" else "old"
        row = self.score(policy)["by_price"]["changed"]["vs_facts"]["procedure"]
        self.assertEqual(row["old_count_bounds"], [6, 7])
        self.assertEqual(row["adjusted"], 4/2**7)
        self.assertEqual(row["worst_adjusted"], 4*9/2**8)

    def test_worst_tail_matches_exhaustive_assignment(self):
        spans = [(-2, -1), (-1, 0), (0, 2), (-2, 2), (0, 0), (1, 2)]
        for base in ([], [(1, 1)]*10, [(-1, -1)]*11):
            worst = 0
            for values in product(*(range(lo, hi+1) for lo, hi in spans+base)):
                n = sum(x != 0 for x in values)
                distance = abs(sum((x > 0)-(x < 0) for x in values))
                extreme = sum(comb(n, i) for i in range(n+1) if abs(2*i-n) >= distance)
                worst = max(worst, extreme/2**n)
            self.assertEqual(scope._worst_p(spans+base), worst)

    def test_wrong_fee_or_missing_cell_fails_closed(self):
        cells = self.panels(lambda *args: "old")
        key = scope.CELLS[-1]
        cells[31][key] = dict(cells[31][key], cost=0)
        with self.assertRaises(ValueError):
            scope.evaluate(cells)
        del cells[31][key]
        with self.assertRaises(ValueError):
            scope.evaluate(cells)
        del cells[31]
        with self.assertRaises(ValueError):
            scope.evaluate(cells)
