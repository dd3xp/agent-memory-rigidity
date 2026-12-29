"""Constructed v68 counterexamples, no transport or archived records."""
from itertools import product
from unittest import TestCase

from rigidity_benchmark import openness47_design as geometry
from rigidity_benchmark.awm64_design import replica
from rigidity_benchmark.price44_request import execute_plan
from rigidity_benchmark.rollup_context_design import LAYOUTS, MATERIALS, PRICES
from rigidity_benchmark.rollup_context_pairs import evaluate


def make(policy):
    panels = {}
    for i, group in enumerate(replica()["schedule"]):
        panel = panels[i] = {}
        for price, changed in PRICES.items():
            job = geometry.task(group, item=dict(width=2, changed=changed))
            plans = {"old": geometry.A, "other": geometry.B, "reject": "0000000"}
            actions = {k: execute_plan(job, geometry.display(bits, group["names"]), "submitted")
                       for k, bits in plans.items()}
            actions["missing"] = None
            for a, t in product(MATERIALS, LAYOUTS):
                panel[price, a, t] = actions[policy(i, price, a, t)]
    return panels


class PairedBills(TestCase):
    def test_same_gap_opposite_explanation(self):
        def cheaper(i, price, arm, tag):
            return "old" if tag != "near" and arm == "procedure" and i < 8 else "other"

        def costlier(i, price, arm, tag):
            return "old" if tag == "near" and arm == "awm_rule" and i < 8 else "other"
        left = evaluate(make(cheaper))
        right = evaluate(make(costlier))
        for p, sign in (("changed", 1), ("stable", -1)):
            for t in ("compact", "early"):
                a = left["by_price"][p]["gaps"][t]
                b = right["by_price"][p]["gaps"][t]
                self.assertEqual(a["effect"], b["effect"])
                self.assertEqual(a["effect"]["total"], 8)
                self.assertEqual(a["effect"]["adjusted"], 1/64 if p == "changed" else None)
                self.assertEqual(a["on_four"]["procedure"]["left_extra_cost"], sign*96)
                self.assertEqual(b["on_four"]["awm_rule"]["left_extra_cost"], -sign*96)
                self.assertEqual(b["on_four"]["procedure"]["left_extra_cost"], 0)
        self.assertEqual(left["stable_by_changed"]["procedure"]["early"]["-1"]["-1"], 8)

    def test_exclusion_changes_direction_bound(self):
        def drop(i, price, arm, tag):
            if arm == "awm_rule" and i == 31 and tag == "near":
                return "reject"
            return "old" if i < 7 and arm == "procedure" and tag == "compact" else "other"
        result = evaluate(make(drop))["by_price"]["changed"]["gaps"]
        effect = result["compact"]["effect"]
        self.assertEqual(effect["four_delivered"], 31)
        self.assertEqual(effect["old_count_bounds"], [7, 8])
        self.assertEqual(effect["adjusted"], 1/32)
        self.assertIsNone(result["early"]["effect"]["adjusted"])
        self.assertEqual(result["early"]["on_four"]["procedure"]["joint"], 31)

    def test_unobserved_fact_stops_both_tests(self):
        def unknown(i, price, arm, tag):
            if i == 31 and arm == "facts" and tag == "compact" and price == "stable":
                return "missing"
            return "old" if arm == "procedure" and tag != "near" else "other"
        panels = make(unknown)
        data = evaluate(panels)
        self.assertEqual(data["observed"], 575)
        for g in data["by_price"]["changed"]["gaps"].values():
            self.assertEqual(g["effect"]["total"], 32)
            self.assertIsNone(g["effect"]["adjusted"])
            self.assertIsNone(g["effect"]["worst_adjusted"])
        del panels[5]["changed", "procedure", "near"]
        with self.assertRaises(ValueError):
            evaluate(panels)

    def test_all_refused_is_not_free(self):
        data = evaluate(make(lambda *_: "reject"))
        for row in data["by_price"].values():
            self.assertGreater(row["arms"]["procedure"]["layouts"]["near"]["rejected_cost"], 0)
            self.assertIsNone(row["gaps"]["early"]["effect"]["total"])
            self.assertIsNone(row["gaps"]["early"]["on_four"]["awm_rule"]["left_extra_cost"])
